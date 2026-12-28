// SPDX-License-Identifier: GPL-2.0-only
#include <linux/inetdevice.h>
#include <linux/mutex.h>
#include <linux/mtk_ppe_med.h>
#include <linux/mtk_ppe_native_eth.h>
#include <linux/rcupdate.h>
#include <linux/slab.h>
#include <linux/suspend.h>
#include "mtk_ppe_native_flow.h"
#include "mtk_ppe_native_ft.h"

struct mtk_ppe_native_eth {
 struct mutex lifecycle;
 struct mtk_ppe_native_eth_spec spec;
 struct mtk_ppe_native_ft *ft;
 struct net_device *selected;
 struct mtk_ppe_eth_route_state route;
 struct notifier_block netdev, inetaddr, med, pm;
 bool netdev_registered, inetaddr_registered, med_registered, pm_registered;
 bool closing, closed, quarantined, paused;
 int stop_error;
 u64 revocations;
};

static int native_eth_port(void *ctx, const struct net_device *dev)
{
 struct mtk_ppe_native_eth *host = ctx;
 int port;
 if (READ_ONCE(host->closing))
  return 0;
 port = host->spec.ops->ethernet_port(host->spec.ctx, dev);
 return port >= 1 && port <= 2 ? port : 0;
}
static int native_ethernet_tag(void *ctx, const struct net_device *dev)
{
 struct mtk_ppe_native_eth *host = ctx;
 return host->spec.ops->ethernet_tag ?
        host->spec.ops->ethernet_tag(host->spec.ctx, dev) : 0;
}
static bool native_eth_bind_device(void *ctx, const struct net_device *dev)
{
 return dev && (dev->features & NETIF_F_HW_TC) && native_eth_port(ctx, dev) != 0;
}
static int native_modem_endpoint(void *ctx, const struct net_device *dev,
                                  struct mtk_ppe_mdma_endpoint *endpoint)
{
 struct mtk_ppe_native_eth *host = ctx;
 if (READ_ONCE(host->closing))
  return -ENODEV;
 return mtk_ppe_ccmni_endpoint(dev, endpoint);
}
static bool native_host_ready(void *ctx)
{
 struct mtk_ppe_native_eth *host = ctx;
 return !READ_ONCE(host->closing) && !READ_ONCE(host->paused) &&
        (!host->selected || ((host->selected->features & NETIF_F_HW_TC) &&
         native_eth_port(host, host->selected) &&
         native_ethernet_tag(host, host->selected) >= 0)) &&
        host->spec.ops->host_ready(host->spec.ctx) && mtk_ppe_med_ready();
}
static int native_select_ethernet(void *ctx, struct net_device *dev)
{
 struct mtk_ppe_native_eth *host = ctx;
 int ret;
 /* Engine mutex and endpoint references protect the borrowed selected device. */
 if (host->route.active || (dev && !native_eth_port(host, dev)))
  return -EBUSY;
 if (dev) {
  if (!(dev->features & NETIF_F_HW_TC))
   return -EOPNOTSUPP;
  /* Establish software-route ownership before the backend touches PPE. */
  ret = host->spec.ops->validate_route(host->spec.ctx, dev);
  if (ret)
   return ret;
 }
 host->selected = dev;
 return 0;
}
static int native_route_ethernet(void *ctx, bool enable)
{
 struct mtk_ppe_native_eth *host = ctx;
 if (!enable && !host->route.active)
  return 0;
 if (!host->selected || (enable && !native_host_ready(host)))
  return -ENODEV;
 return host->spec.ops->route(host->spec.ctx, host->selected, enable, &host->route);
}
static const struct mtk_ppe_native_flow_ops native_flow_ops = {
 .ethernet_port = native_eth_port, .modem_endpoint = native_modem_endpoint,
 .ready = native_host_ready, .select_ethernet = native_select_ethernet,
 .ethernet_tag = native_ethernet_tag,
};
static const struct mtk_ppe_native_ft_ops native_ft_ops = {
 .is_ethernet = native_eth_bind_device,
};

int mtk_ppe_native_eth_revoke(struct mtk_ppe_native_eth *host)
{
 int ret;
 if (!host)
  return 0;
 mutex_lock(&host->lifecycle);
 if (host->closing) {
  ret = -ENODEV;
 } else {
  host->revocations++;
  ret = mtk_ppe_native_ft_revoke(host->ft);
 }
 mutex_unlock(&host->lifecycle);
 return ret;
}

int mtk_ppe_native_eth_pause(struct mtk_ppe_native_eth *host)
{
 int ret;
 if (!host)
  return 0;
 mutex_lock(&host->lifecycle);
 WRITE_ONCE(host->paused, true);
 ret = host->closing ? -ENODEV : mtk_ppe_native_ft_revoke(host->ft);
 mutex_unlock(&host->lifecycle);
 return ret;
}

int mtk_ppe_native_eth_resume(struct mtk_ppe_native_eth *host)
{
 int ret;
 if (!host)
  return 0;
 mutex_lock(&host->lifecycle);
 if (host->closing)
  ret = -ENODEV;
 else {
  WRITE_ONCE(host->paused, false);
  ret = mtk_ppe_native_ft_prepare_software(host->ft);
 }
 mutex_unlock(&host->lifecycle);
 return ret;
}

static bool native_related_device(struct mtk_ppe_native_eth *host,
                                   struct net_device *dev)
{
 struct mtk_ppe_mdma_endpoint endpoint = {};
 struct mtk_ppe_native_flow_status status;
 bool related;
 /* Withdrawal may already have removed a modem driver's registration/backref.
  * The retained active endpoint still needs grant revocation in that case. */
 if (!mtk_ppe_native_ft_status(host->ft, dev, &status) && status.related)
  return true;
 if (native_eth_port(host, dev))
  return true;
 /* Notifications provide a live borrowed device; retain it across the RCU
  * authentication operation just as the native replacement path does. */
 dev_hold(dev);
 rcu_read_lock();
 related = !mtk_ppe_ccmni_endpoint(dev, &endpoint);
 rcu_read_unlock();
 dev_put(dev);
 return related;
}

static int native_netdev_event(struct notifier_block *notifier,
                                unsigned long event, void *data)
{
 struct mtk_ppe_native_eth *host = container_of(notifier, struct mtk_ppe_native_eth, netdev);
 struct net_device *dev = netdev_notifier_info_to_dev(data);
 if (READ_ONCE(host->closing))
  return NOTIFY_DONE;
 switch (event) {
 case NETDEV_REGISTER:
 case NETDEV_CHANGEUPPER:
 case NETDEV_CHANGELOWERSTATE:
 case NETDEV_GOING_DOWN:
 case NETDEV_DOWN:
 case NETDEV_UNREGISTER:
 case NETDEV_CHANGE:
 case NETDEV_PRECHANGEMTU:
 case NETDEV_CHANGEMTU:
 case NETDEV_PRE_CHANGEADDR:
 case NETDEV_CHANGEADDR:
 case NETDEV_FEAT_CHANGE:
  if (native_related_device(host, dev))
   mtk_ppe_native_eth_revoke(host);
  break;
 default:
  break;
 }
 return NOTIFY_DONE;
}

static int native_inetaddr_event(struct notifier_block *notifier,
                                  unsigned long event, void *data)
{
 struct mtk_ppe_native_eth *host = container_of(notifier, struct mtk_ppe_native_eth, inetaddr);
 struct in_ifaddr *address = data;
 (void)event;
 if (!READ_ONCE(host->closing) && address && address->ifa_dev &&
     native_related_device(host, address->ifa_dev->dev))
  mtk_ppe_native_eth_revoke(host);
 return NOTIFY_DONE;
}

static int native_med_event(struct notifier_block *notifier,
                             unsigned long event, void *data)
{
 struct mtk_ppe_native_eth *host = container_of(notifier, struct mtk_ppe_native_eth, med);
 struct mtk_ppe_med_status status;
 (void)data;
 if (READ_ONCE(host->closing))
  return NOTIFY_DONE;
 mtk_ppe_native_eth_revoke(host);
 if (event == MTK_PPE_MED_READY && !READ_ONCE(host->paused)) {
  mutex_lock(&host->lifecycle);
  if (!host->closing && mtk_ppe_native_ft_prepare_software(host->ft))
   dev_warn_ratelimited(host->spec.dev, "native PPE software receive initialization unavailable\n");
  mutex_unlock(&host->lifecycle);
 }
 if (event == MTK_PPE_MED_FAULT) {
  mtk_ppe_med_status(&status);
  dev_warn_ratelimited(host->spec.dev,
      "native PPE MED fault: epoch=%llu timeouts=%llu bad_index=%llu\n",
      (unsigned long long)status.generation, (unsigned long long)status.timeouts,
      (unsigned long long)status.bad_index);
 }
 return NOTIFY_OK;
}

static int native_pm_event(struct notifier_block *notifier,
                            unsigned long event, void *data)
{
 struct mtk_ppe_native_eth *host = container_of(notifier, struct mtk_ppe_native_eth, pm);
 (void)data;
 if (READ_ONCE(host->closing))
  return NOTIFY_DONE;
 switch (event) {
 case PM_SUSPEND_PREPARE:
 case PM_HIBERNATION_PREPARE:
 case PM_RESTORE_PREPARE:
  return mtk_ppe_native_eth_pause(host) ? NOTIFY_BAD : NOTIFY_OK;
 case PM_POST_SUSPEND:
 case PM_POST_HIBERNATION:
 case PM_POST_RESTORE:
  /* Also reopen after an aborted suspend. A MAC that is still gated resumes
   * through mtk_open instead; never access PPE with withdrawn host clocks.
   */
  if (host->spec.ops->host_ready(host->spec.ctx))
   return mtk_ppe_native_eth_resume(host) ? NOTIFY_BAD : NOTIFY_OK;
  return NOTIFY_DONE;
 default:
  return NOTIFY_DONE;
 }
}

int mtk_ppe_native_eth_stop(struct mtk_ppe_native_eth *host)
{
 int ret;
 if (!host)
  return 0;
 mutex_lock(&host->lifecycle);
 if (host->closing) {
  ret = host->closed ? host->stop_error : -EBUSY;
  mutex_unlock(&host->lifecycle);
  return ret;
 }
 WRITE_ONCE(host->closing, true);
 mutex_unlock(&host->lifecycle);
 /* Do not hold lifecycle/FT/flow locks while synchronously draining listeners. */
 if (host->pm_registered)
  unregister_pm_notifier(&host->pm);
 if (host->med_registered)
  mtk_ppe_med_unregister_notifier(&host->med);
 if (host->inetaddr_registered)
  unregister_inetaddr_notifier(&host->inetaddr);
 if (host->netdev_registered)
  unregister_netdevice_notifier(&host->netdev);
 ret = mtk_ppe_native_ft_stop(host->ft);
 mutex_lock(&host->lifecycle);
 host->stop_error = ret;
 host->quarantined = !!ret;
 host->closed = true;
 mutex_unlock(&host->lifecycle);
 return ret;
}

void mtk_ppe_native_eth_put(struct mtk_ppe_native_eth *host)
{
 if (!host)
  return;
 if (WARN_ON_ONCE(!host->closed))
  return;
 mtk_ppe_native_ft_put(host->ft);
 /* Preserve the context as well as the engine after an unproven DMA stop. */
 if (!host->quarantined)
  kfree(host);
}

int mtk_ppe_native_eth_setup(struct mtk_ppe_native_eth *host,
                            struct net_device *dev, enum tc_setup_type type,
                            void *type_data)
{
 return host ? mtk_ppe_native_ft_setup(host->ft, dev, type, type_data) : -EOPNOTSUPP;
}

void mtk_ppe_native_eth_stats(struct mtk_ppe_native_eth *host, u64 *data)
{
 struct mtk_ppe_native_flow_status flow;
 struct mtk_ppe_med_status med;
 memset(data, 0, sizeof(*data) * MTK_NATIVE_STAT_COUNT);
 if (!host)
  return;
 mutex_lock(&host->lifecycle);
 data[MTK_NATIVE_PRESENT] = 1;
 data[MTK_NATIVE_REVOKES] = host->revocations;
 data[MTK_NATIVE_QUARANTINED] = host->quarantined;
 if (host->closing)
  goto out;
 mtk_ppe_med_status(&med);
 data[MTK_NATIVE_READY] = native_host_ready(host);
 data[MTK_NATIVE_MED_READY] = med.ready;
 data[MTK_NATIVE_MED_GENERATION] = med.generation;
 data[MTK_NATIVE_MED_CONSUMED] = med.consumed;
 data[MTK_NATIVE_MED_DROPPED] = med.dropped;
 data[MTK_NATIVE_MED_UNAVAILABLE] = med.unavailable;
 data[MTK_NATIVE_MED_BAD_INDEX] = med.bad_index;
 data[MTK_NATIVE_MED_TIMEOUTS] = med.timeouts;
 data[MTK_NATIVE_MED_FAULTED] = med.faulted;
 if (mtk_ppe_native_ft_status(host->ft, NULL, &flow))
  goto out;
 data[MTK_NATIVE_ENABLED] = flow.enabled;
 if (host->spec.software_transport && !flow.enabled)
  data[MTK_NATIVE_READY] = 0;
 data[MTK_NATIVE_DMA_SAFE] = flow.dma_safe;
 data[MTK_NATIVE_DEAD] = flow.dead;
 data[MTK_NATIVE_QUARANTINED] = flow.quarantined;
 data[MTK_NATIVE_TABLE_ENTRIES] = flow.table_entries;
 data[MTK_NATIVE_FLOW_LIMIT] = flow.flow_limit;
 data[MTK_NATIVE_ACCEPTED] = flow.accepted;
 data[MTK_NATIVE_REFUSED] = flow.refused;
 data[MTK_NATIVE_REFUSED_RULE] = flow.refused_by[MTK_PPE_REFUSED_RULE];
 data[MTK_NATIVE_REFUSED_UNAVAILABLE] = flow.refused_by[MTK_PPE_REFUSED_UNAVAILABLE];
 data[MTK_NATIVE_REFUSED_TOPOLOGY] = flow.refused_by[MTK_PPE_REFUSED_TOPOLOGY];
 data[MTK_NATIVE_REFUSED_ENDPOINT] = flow.refused_by[MTK_PPE_REFUSED_ENDPOINT];
 data[MTK_NATIVE_REFUSED_DUPLICATE] = flow.refused_by[MTK_PPE_REFUSED_DUPLICATE];
 data[MTK_NATIVE_REFUSED_FULL] = flow.refused_by[MTK_PPE_REFUSED_FULL];
 data[MTK_NATIVE_REFUSED_TABLE] = flow.refused_by[MTK_PPE_REFUSED_TABLE];
 data[MTK_NATIVE_RETIRED] = flow.retired;
 data[MTK_NATIVE_HW_FAULTS] = flow.faults;
 data[MTK_NATIVE_ACTIVE_UP] = flow.active[0];
 data[MTK_NATIVE_ACTIVE_DOWN] = flow.active[1];
 data[MTK_NATIVE_SLOTS_UP] = flow.slots[0];
 data[MTK_NATIVE_SLOTS_DOWN] = flow.slots[1];
 data[MTK_NATIVE_BYTES_UP] = flow.bytes[0];
 data[MTK_NATIVE_BYTES_DOWN] = flow.bytes[1];
 data[MTK_NATIVE_PACKETS_UP] = flow.packets[0];
 data[MTK_NATIVE_PACKETS_DOWN] = flow.packets[1];
 data[MTK_NATIVE_LAST_POLL_UP] = flow.last_poll[0];
 data[MTK_NATIVE_LAST_POLL_DOWN] = flow.last_poll[1];
out:
 mutex_unlock(&host->lifecycle);
}

int mtk_ppe_native_eth_create(const struct mtk_ppe_native_eth_spec *spec,
                             struct mtk_ppe_native_eth **result)
{
 struct mtk_ppe_native_flow *engine = NULL;
 struct mtk_ppe_native_flow_spec flow = {};
 struct mtk_ppe_native_eth *host;
 int ret;
 if (!spec || !result || *result || !spec->dev || !spec->dev->driver ||
     !spec->ctx || !spec->fe || !spec->fe_bytes || !spec->ethsys ||
     !spec->ops || !spec->ops->ethernet_port || !spec->ops->host_ready ||
     !spec->ops->validate_route || !spec->ops->route)
  return -EINVAL;
 if (spec->dev->driver->owner)
  return -EOPNOTSUPP;
 if (spec->soc != MTK_PPE_NATIVE_MT6890 && spec->soc != MTK_PPE_NATIVE_MT6990)
  return -EOPNOTSUPP;
 host = kzalloc(sizeof(*host), GFP_KERNEL);
 if (!host)
  return -ENOMEM;
 mutex_init(&host->lifecycle);
 host->spec = *spec;
 host->paused = spec->software_transport;
 flow.hardware = (struct mtk_ppe_native_host) {
  .dev = spec->dev, .fe = spec->fe, .fe_bytes = spec->fe_bytes,
  .ethsys = spec->ethsys, .ctx = host, .route_ethernet = native_route_ethernet,
  .profile = spec->soc == MTK_PPE_NATIVE_MT6890 ?
             &mtk_ppe_profile_mt6890 : &mtk_ppe_profile_mt6990,
 };
 flow.ops = &native_flow_ops;
 flow.software_transport = spec->software_transport;
 flow.ctx = host;
 ret = mtk_ppe_native_flow_create(&flow, &engine);
 if (ret)
  goto free_host;
 ret = mtk_ppe_native_ft_create(engine, &native_ft_ops, host, &host->ft);
 if (ret) {
  if (mtk_ppe_native_flow_free(engine))
   return ret; /* intentional permanent retention after refused safe free */
  goto free_host;
 }
 host->netdev.notifier_call = native_netdev_event;
 host->netdev.priority = 100;
 host->inetaddr.notifier_call = native_inetaddr_event;
 host->med.notifier_call = native_med_event;
 host->pm.notifier_call = native_pm_event;
 ret = register_netdevice_notifier(&host->netdev);
 if (ret)
  goto close_host;
 host->netdev_registered = true;
 ret = register_inetaddr_notifier(&host->inetaddr);
 if (ret)
  goto close_host;
 host->inetaddr_registered = true;
 ret = mtk_ppe_med_register_notifier(&host->med);
 if (ret)
  goto close_host;
 host->med_registered = true;
 ret = register_pm_notifier(&host->pm);
 if (ret)
  goto close_host;
 host->pm_registered = true;
 *result = host;
 return 0;
close_host:
 mtk_ppe_native_eth_stop(host);
 mtk_ppe_native_eth_put(host);
 return ret;
free_host:
 kfree(host);
 return ret;
}
