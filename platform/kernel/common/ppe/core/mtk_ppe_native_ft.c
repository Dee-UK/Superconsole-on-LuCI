// SPDX-License-Identifier: GPL-2.0-only
#include <linux/err.h>
#include <linux/kref.h>
#include <linux/mutex.h>
#include <linux/rwsem.h>
#include <linux/slab.h>
#include <net/flow_offload.h>
#include <net/net_namespace.h>
#include "mtk_ppe_native_flow.h"
#include "mtk_ppe_native_ft.h"

struct mtk_ppe_native_ft {
 struct kref refs;
 struct rw_semaphore gate;
 struct mutex bindings_lock;
 struct list_head driver_blocks;
 struct mtk_ppe_native_flow *engine;
 const struct mtk_ppe_native_ft_ops *ops;
 void *ctx;
 const void *block;
 unsigned int bindings, stale;
 bool closed, revoked;
 int stop_error;
};
struct native_ft_binding {
 struct mtk_ppe_native_ft *ft;
 struct net_device *dev;
 struct net *net; /* borrowed from the live native block, no namespace cycle */
 const void *block;
};

static void free_frontend(struct kref *refs)
{
 struct mtk_ppe_native_ft *ft = container_of(refs, struct mtk_ppe_native_ft, refs);
 kfree(ft);
}

static int native_ft_callback(enum tc_setup_type type, void *type_data, void *priv)
{
 struct native_ft_binding *binding = priv;
 struct mtk_ppe_native_ft *ft = binding->ft;
 struct flow_cls_offload *flow = type_data;
 int ret = -EOPNOTSUPP;
 if (type != TC_SETUP_CLSFLOWER || !flow)
  return ret;
 down_read(&ft->gate);
 if (ft->closed || !ft->engine)
  goto out;
 switch (flow->command) {
 case FLOW_CLS_REPLACE:
  /* Only the current native block holds authority; a replaced block's
   * remaining bindings are stale until nftables releases them. */
  if (!ft->revoked && binding->block == ft->block)
   ret = mtk_ppe_native_flow_replace(ft->engine, binding->block, binding->net, flow);
  break;
 case FLOW_CLS_DESTROY:
  ret = mtk_ppe_native_flow_destroy(ft->engine, binding->block, flow->cookie);
  break;
 case FLOW_CLS_STATS:
  ret = mtk_ppe_native_flow_stats(ft->engine, binding->block, flow->cookie, &flow->stats);
  break;
 default:
  break;
 }
out:
 up_read(&ft->gate);
 return ret;
}

static void release_binding(void *priv)
{
 struct native_ft_binding *binding = priv;
 struct mtk_ppe_native_ft *ft = binding->ft;
 down_read(&ft->gate);
 mutex_lock(&ft->bindings_lock);
 /* Native release follows callback removal under its block write lock. */
 if (binding->block == ft->block) {
  ft->revoked = true; /* remaining bindings cannot renew a withdrawn grant */
  if (ft->engine)
   mtk_ppe_native_flow_flush_block(ft->engine, binding->block);
  ft->bindings--;
  if (!ft->bindings)
   ft->block = NULL;
 } else {
  ft->stale--; /* a superseded block: its flows already stopped at handover */
 }
 mutex_unlock(&ft->bindings_lock);
 up_read(&ft->gate);
 dev_put(binding->dev);
 kfree(binding);
 kref_put(&ft->refs, free_frontend);
}

int mtk_ppe_native_ft_create(struct mtk_ppe_native_flow *engine,
                            const struct mtk_ppe_native_ft_ops *ops, void *ctx,
                            struct mtk_ppe_native_ft **result)
{
 struct mtk_ppe_native_ft *ft;
 if (!engine || !ops || !ops->is_ethernet || !result || *result)
  return -EINVAL;
 ft = kzalloc(sizeof(*ft), GFP_KERNEL);
 if (!ft)
  return -ENOMEM;
 kref_init(&ft->refs);
 init_rwsem(&ft->gate);
 mutex_init(&ft->bindings_lock);
 INIT_LIST_HEAD(&ft->driver_blocks);
 ft->engine = engine;
 ft->ops = ops;
 ft->ctx = ctx;
 *result = ft;
 return 0;
}

int mtk_ppe_native_ft_setup(struct mtk_ppe_native_ft *ft,
                           struct net_device *dev, enum tc_setup_type type,
                           void *type_data)
{
 struct flow_block_offload *bo = type_data;
 struct native_ft_binding *binding;
 struct flow_block_cb *cb;
 int ret = -EOPNOTSUPP;
 if (!ft || !dev || type != TC_SETUP_FT || !bo || !bo->block ||
     bo->binder_type != FLOW_BLOCK_BINDER_TYPE_CLSACT_INGRESS ||
     !bo->net || !net_eq(bo->net, dev_net(dev)))
  return ret;
 down_read(&ft->gate);
 mutex_lock(&ft->bindings_lock);
 bo->driver_block_list = &ft->driver_blocks;
 bo->unlocked_driver_cb = true;
 cb = flow_block_cb_lookup(bo->block, native_ft_callback, dev);
 switch (bo->command) {
 case FLOW_BLOCK_BIND:
  if (ft->closed || !ft->engine || cb ||
      !ft->ops->is_ethernet(ft->ctx, dev) ||
      (ft->block == bo->block && ft->revoked))
   break;
  binding = kzalloc(sizeof(*binding), GFP_KERNEL);
  if (!binding) {
   ret = -ENOMEM;
   break;
  }
  binding->ft = ft;
  binding->dev = dev;
  binding->net = bo->net;
  binding->block = bo->block;
  cb = flow_block_cb_alloc(native_ft_callback, dev, binding, release_binding);
  if (IS_ERR(cb)) {
   ret = PTR_ERR(cb);
   kfree(binding);
   break;
  }
  kref_get(&ft->refs);
  dev_hold(dev);
  if (ft->block != bo->block) {
   /* Only a fresh native block renews authority. A replacement block (an
    * atomic nftables table/flowtable replacement binds the new block before
    * releasing the old one) takes over: the old block's flows stop now and its
    * bindings stay refused until native release. */
   if (ft->block)
    mtk_ppe_native_flow_flush_block(ft->engine, ft->block);
   ft->stale += ft->bindings;
   ft->bindings = 0;
   ft->revoked = false;
  }
  ft->bindings++;
  ft->block = bo->block;
  flow_block_cb_add(cb, bo);
  list_add_tail(&cb->driver_list, &ft->driver_blocks);
  ret = 0;
  break;
 case FLOW_BLOCK_UNBIND:
  if (!cb || ((struct native_ft_binding *)flow_block_cb_priv(cb))->ft != ft)
   break;
  flow_block_cb_remove(cb, bo);
  list_del(&cb->driver_list);
  ret = 0;
  break;
 default:
  break;
 }
 mutex_unlock(&ft->bindings_lock);
 up_read(&ft->gate);
 return ret;
}

int mtk_ppe_native_ft_prepare_software(struct mtk_ppe_native_ft *ft)
{
 int ret;
 if (!ft)
  return -EINVAL;
 down_read(&ft->gate);
 ret = ft->closed ? -ENODEV : mtk_ppe_native_flow_prepare_software(ft->engine);
 up_read(&ft->gate);
 return ret;
}

int mtk_ppe_native_ft_revoke(struct mtk_ppe_native_ft *ft)
{
 int ret;
 if (!ft)
  return -EINVAL;
 down_write(&ft->gate);
 ft->revoked = true;
 ret = ft->closed ? -ENODEV : mtk_ppe_native_flow_pause(ft->engine);
 up_write(&ft->gate);
 return ret;
}

int mtk_ppe_native_ft_status(struct mtk_ppe_native_ft *ft,
                             const struct net_device *dev,
                             struct mtk_ppe_native_flow_status *status)
{
 int ret;
 if (!ft || !status)
  return -EINVAL;
 down_read(&ft->gate);
 ret = ft->closed || !ft->engine ? -ENODEV :
       mtk_ppe_native_flow_status(ft->engine, dev, status);
 up_read(&ft->gate);
 return ret;
}

int mtk_ppe_native_ft_stop(struct mtk_ppe_native_ft *ft)
{
 int ret;
 if (!ft)
  return -EINVAL;
 down_write(&ft->gate);
 if (!ft->closed) {
  ft->closed = ft->revoked = true;
  ft->stop_error = mtk_ppe_native_flow_free(ft->engine);
  /* Failed free quarantines engine/DMA/reservation; never use it again. */
  ft->engine = NULL;
 }
 ret = ft->stop_error;
 up_write(&ft->gate);
 return ret;
}

void mtk_ppe_native_ft_put(struct mtk_ppe_native_ft *ft)
{
 if (!ft)
  return;
 if (WARN_ON_ONCE(!ft->closed || ft->engine))
  return;
 kref_put(&ft->refs, free_frontend);
}
