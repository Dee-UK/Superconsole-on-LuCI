// SPDX-License-Identifier: GPL-2.0-only
#include <linux/mutex.h>
#include <linux/rtnetlink.h>
#include <linux/slab.h>
#include <linux/wait.h>
#include <linux/rcupdate.h>
#include "mtk_ppe_resources.h"
#include <linux/mtk_ppe_mdma_path.h>

struct mtk_ppe_resource_provider {
	struct mtk_ppe_resource_spec spec;
	wait_queue_head_t idle;
	struct mutex backend_lock;
	unsigned int users;
	bool draining;
	bool quiesced;
	bool quarantined;
};

struct mtk_ppe_resource_lease {
	struct mtk_ppe_resource_provider *provider;
	struct net_device *dev;
};

static DEFINE_MUTEX(resource_lock);
static struct mtk_ppe_resource_provider *resource_provider;
static bool resource_ready;

static struct mtk_ppe_resource_provider *mtk_ppe_resources_take(void)
{
	struct mtk_ppe_resource_provider *p;

	mutex_lock(&resource_lock);
	p = resource_provider;
	if (!p || p->draining || !try_module_get(p->spec.owner))
		p = NULL;
	else
		p->users++;
	mutex_unlock(&resource_lock);
	return p;
}

static void mtk_ppe_resources_drop(struct mtk_ppe_resource_provider *p, bool module_ref)
{
	/* Keep the final decrement/wakeup inside the mutex. A remover rechecks
	 * under this mutex before freeing, so it cannot free the waitqueue between
	 * the decrement and wakeup. Module put precedes the last provider access.
	 */
	if (module_ref)
		module_put(p->spec.owner);
	mutex_lock(&resource_lock);
	p->users--;
	if (!p->users)
		wake_up_all(&p->idle);
	mutex_unlock(&resource_lock);
}

int mtk_ppe_resources_reserve(const struct mtk_ppe_resource_spec *spec,
			      struct mtk_ppe_resource_provider **provider)
{
	struct mtk_ppe_resource_provider *p;
	int ret = 0;

	if (!provider || *provider || !spec || !spec->parent || !spec->ops ||
	    !spec->ops->owns_endpoint || !spec->ops->flush_dev || !spec->ops->quiesce)
		return -EINVAL;
	if (!smp_load_acquire(&resource_ready))
		return -EAGAIN;
	if (IS_ENABLED(CONFIG_HW_NAT) || IS_ENABLED(CONFIG_NETFILTER_XT_TARGET_FLOWOFFLOAD))
		return -EBUSY;
	p = kzalloc(sizeof(*p), GFP_KERNEL);
	if (!p)
		return -ENOMEM;
	p->spec = *spec;
	get_device(p->spec.parent);
	init_waitqueue_head(&p->idle);
	mutex_init(&p->backend_lock);
	mutex_lock(&resource_lock);
	if (resource_provider)
		ret = -EBUSY;
	else {
		resource_provider = p;
		*provider = p;
	}
	mutex_unlock(&resource_lock);
	if (ret) {
		put_device(p->spec.parent);
		kfree(p);
	}
	return ret;
}
EXPORT_SYMBOL_GPL(mtk_ppe_resources_reserve);

void mtk_ppe_resources_remove(struct mtk_ppe_resource_provider *p)
{
	if (!p)
		return;
	mutex_lock(&resource_lock);
	/* Removal is single-owner and synchronous; retain the reservation until
	 * all users and common-core backend operations have been drained.
	 */
	if (resource_provider != p || p->draining) {
		mutex_unlock(&resource_lock);
		return;
	}
	p->draining = true;
	mutex_unlock(&resource_lock);
	wait_event(p->idle, !READ_ONCE(p->users));
	/* New notifier flushes can still enter while draining. Serialize them
	 * with quiesce, and make late unregister wait for quiesce before returning.
	 * No new setup lease can enter once draining is set.
	 */
	mutex_lock(&p->backend_lock);
	p->spec.ops->quiesce(p->spec.ctx);
	p->quiesced = true;
	mutex_unlock(&p->backend_lock);
	for (;;) {
		wait_event(p->idle, !READ_ONCE(p->users));
		mutex_lock(&resource_lock);
		if (!p->users) {
			resource_provider = NULL;
			mutex_unlock(&resource_lock);
			break;
		}
		mutex_unlock(&resource_lock);
	}
	put_device(p->spec.parent);
	kfree(p);
}
EXPORT_SYMBOL_GPL(mtk_ppe_resources_remove);

static int mtk_ppe_resources_acquire(const struct net_device_path *path,
				     struct mtk_ppe_resource_lease **lease,
				     bool flow_worker)
{
	struct net_device_path actual = {};
	struct net_device_path_ctx ctx = {};
	struct mtk_ppe_resource_provider *p;
	struct mtk_ppe_resource_lease *l;
	const struct net_device *route_dev;
	struct net_device *dev;
	int ret;

	if (!lease || *lease || !mtk_ppe_mdma_path_valid(path))
		return -EINVAL;
	route_dev = path->dev;
	if (route_dev->reg_state != NETREG_REGISTERED || !route_dev->netdev_ops ||
	    !route_dev->netdev_ops->ndo_fill_forward_path)
		return -ENODEV;
	p = mtk_ppe_resources_take();
	if (!p)
		return -EOPNOTSUPP;
	l = kzalloc(sizeof(*l), GFP_KERNEL);
	if (!l) {
		ret = -ENOMEM;
		goto drop;
	}
	/* Obtain the mutable reference through the native namespace/index lookup,
	 * never cast away the forward-path API's const view. Pointer equality
	 * rejects stale/aliased identities even if an index has been reused.
	 */
	dev = dev_get_by_index(dev_net(route_dev), route_dev->ifindex);
	if (dev != route_dev) {
		if (dev)
			dev_put(dev);
		ret = -ENODEV;
		goto free_lease;
	}
	/* A worker must authenticate the endpoint before dereferencing its private
	 * driver path, without relying on caller-held RTNL. The backend mutex and
	 * unregister flush serialize the final commit, not this borrowed hint.
	 */
	if (flow_worker && !p->spec.ops->owns_endpoint(p->spec.ctx, dev, path)) {
		ret = -EACCES;
		goto free;
	}
	if (flow_worker)
		rcu_read_lock();
	ctx.dev = dev;
	ret = dev->netdev_ops->ndo_fill_forward_path(&ctx, &actual);
	if (flow_worker)
		rcu_read_unlock();
	if (ret) {
		if (ret > 0)
			ret = -EPROTO;
		goto free;
	}
	if (READ_ONCE(dev->reg_state) != NETREG_REGISTERED || ctx.dev ||
	    !mtk_ppe_mdma_path_valid(&actual) || actual.dev != dev ||
	    actual.mtk_mdma.ntype != path->mtk_mdma.ntype ||
	    actual.mtk_mdma.chid != path->mtk_mdma.chid ||
	    actual.mtk_mdma.ppe_idx != path->mtk_mdma.ppe_idx) {
		ret = -ESTALE;
		goto free;
	}
	if (!p->spec.ops->owns_endpoint(p->spec.ctx, dev, &actual)) {
		ret = -EACCES;
		goto free;
	}
	l->provider = p;
	l->dev = dev;
	*lease = l;
	return 0;
free:
	dev_put(dev);
free_lease:
	kfree(l);
drop:
	mtk_ppe_resources_drop(p, true);
	return ret;
}

int mtk_ppe_resources_get(const struct net_device_path *path,
			  struct mtk_ppe_resource_lease **lease)
{
	ASSERT_RTNL();
	return mtk_ppe_resources_acquire(path, lease, false);
}
EXPORT_SYMBOL_GPL(mtk_ppe_resources_get);

int mtk_ppe_resources_get_flow(const struct net_device_path *path,
			       struct mtk_ppe_resource_lease **lease)
{
	return mtk_ppe_resources_acquire(path, lease, true);
}
EXPORT_SYMBOL_GPL(mtk_ppe_resources_get_flow);

void mtk_ppe_resources_put(struct mtk_ppe_resource_lease *lease)
{
	if (!lease)
		return;
	dev_put(lease->dev);
	mtk_ppe_resources_drop(lease->provider, true);
	kfree(lease);
}
EXPORT_SYMBOL_GPL(mtk_ppe_resources_put);

int mtk_ppe_resources_quarantine(struct mtk_ppe_resource_provider *p)
{
	if (!p)
		return -EINVAL;
	mutex_lock(&resource_lock);
	if (resource_provider != p || p->spec.owner) {
		mutex_unlock(&resource_lock);
		return -EOPNOTSUPP;
	}
	if (p->quarantined) {
		mutex_unlock(&resource_lock);
		return 0;
	}
	if (p->draining) {
		mutex_unlock(&resource_lock);
		return -EBUSY;
	}
	p->draining = true;
	mutex_unlock(&resource_lock);
	wait_event(p->idle, !READ_ONCE(p->users));
	mutex_lock(&p->backend_lock);
	/* The caller already stopped future hardware/adapter accesses. Do not
	 * call back into a failed owner or release a possibly reachable table.
	 */
	p->quiesced = true;
	mutex_unlock(&p->backend_lock);
	for (;;) {
		wait_event(p->idle, !READ_ONCE(p->users));
		mutex_lock(&resource_lock);
		if (!p->users)
			break;
		mutex_unlock(&resource_lock);
	}
	p->quarantined = true;
	mutex_unlock(&resource_lock);
	return 0;
}
EXPORT_SYMBOL_GPL(mtk_ppe_resources_quarantine);

static int mtk_ppe_resource_netdev_event(struct notifier_block *nb,
				       unsigned long event, void *ptr)
{
	struct mtk_ppe_resource_provider *p;
	const struct net_device *dev;

	if (event != NETDEV_UNREGISTER)
		return NOTIFY_DONE;
	/* A notifier must not skip an unregister merely because removal has
	 * started. Borrow the provider's teardown lifetime even if its module is
	 * going away: its owner must remove before freeing ops/context or leaving
	 * module exit, and removal waits for these users as well as setup leases.
	 */
	mutex_lock(&resource_lock);
	p = resource_provider;
	if (p)
		p->users++;
	mutex_unlock(&resource_lock);
	if (!p)
		return NOTIFY_DONE;
	dev = netdev_notifier_info_to_dev(ptr);
	mutex_lock(&p->backend_lock);
	if (!p->quiesced)
		p->spec.ops->flush_dev(p->spec.ctx, dev);
	mutex_unlock(&p->backend_lock);
	mtk_ppe_resources_drop(p, false);
	return NOTIFY_DONE;
}

static struct notifier_block mtk_ppe_resource_notifier = {
	.notifier_call = mtk_ppe_resource_netdev_event,
};

static int __init mtk_ppe_resources_init(void)
{
	int ret = register_netdevice_notifier(&mtk_ppe_resource_notifier);
	if (!ret)
		smp_store_release(&resource_ready, true);
	return ret;
}

static void __exit mtk_ppe_resources_exit(void)
{
	smp_store_release(&resource_ready, false);
	unregister_netdevice_notifier(&mtk_ppe_resource_notifier);
}
#ifdef MODULE
module_init(mtk_ppe_resources_init);
#else
/* Network core uses subsys_initcall; prepare its notifier after that entire
 * level and before device-init Ethernet probes can construct a provider. */
subsys_initcall_sync(mtk_ppe_resources_init);
#endif
module_exit(mtk_ppe_resources_exit);
MODULE_DESCRIPTION("Common MediaTek native PPE resource lifetime and endpoint ownership");
MODULE_LICENSE("GPL");
