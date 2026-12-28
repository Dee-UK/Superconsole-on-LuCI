// SPDX-License-Identifier: GPL-2.0-only
#include <linux/jiffies.h>
#include <linux/list.h>
#include <linux/mutex.h>
#include <linux/rcupdate.h>
#include <linux/slab.h>
#include <net/net_namespace.h>
#include "mtk_ppe_flow_rule.h"
#include "mtk_ppe_native_flow.h"
#include "mtk_ppe_resources.h"

/* Bounded first trial: one FT block, one authenticated Ethernet/cellular pair.
 * A resource miss, unsupported route or full table remains software-forwarded.
 */
#define NATIVE_FLOW_LIMIT 256
struct native_flow_entry {
 struct list_head list;
 const void *block;
 unsigned long cookie;
 u8 encoded[MTK_PPE_NATIVE_ENTRY_BYTES];
 struct net_device *ingress, *egress;
 unsigned int engine;
 u16 index;
 u64 lastused;
};
struct mtk_ppe_native_flow {
 struct mutex lock;
 struct list_head flows;
 struct mtk_ppe_native_flow_spec spec;
 struct mtk_ppe_native_hw hw;
 struct mtk_ppe_resource_provider *resources;
 struct net_device *lan, *wan;
 const void *block;
 unsigned int count;
 bool dead, quarantined;
 u64 accepted, refused, retired;
 u64 refused_by[MTK_PPE_REFUSED_REASONS];
 u64 bytes[2], packets[2], last_poll[2];
 unsigned int slots[2];
};

static struct native_flow_entry *find_flow(struct mtk_ppe_native_flow *ppe,
                                          const void *block, unsigned long cookie)
{
 struct native_flow_entry *entry;
 list_for_each_entry(entry, &ppe->flows, list)
  if (entry->block == block && entry->cookie == cookie)
   return entry;
 return NULL;
}
static void remove_flow(struct mtk_ppe_native_flow *ppe, struct native_flow_entry *entry)
{
 mtk_ppe_native_hw_invalidate(&ppe->hw, entry->engine, entry->index);
 list_del(&entry->list);
 ppe->count--;
 dev_put(entry->ingress);
 dev_put(entry->egress);
 kfree(entry);
}
static int stop_flows(struct mtk_ppe_native_flow *ppe)
{
 struct native_flow_entry *entry, *next;
 int ret = 0;
 /* Revoking empty policy must not reset a live software receive transport.
  * A physical pause changes ready first; teardown marks dead before entering.
  */
 if (ppe->spec.software_transport && ppe->hw.enabled && !ppe->count &&
     !ppe->lan && !ppe->dead && ppe->spec.ops->ready(ppe->spec.ctx))
  return 0;
 list_for_each_entry_safe(entry, next, &ppe->flows, list)
  remove_flow(ppe, entry);
 if (ppe->hw.enabled || (ppe->hw.dma_exposed && !ppe->hw.dma_safe))
  ret = mtk_ppe_native_hw_stop(&ppe->hw);
 if (ret) {
  WRITE_ONCE(ppe->dead, true);
  ppe->quarantined = true;
  /* Preserve context/DMA/reservation, with no future adapter dereference. */
  return ret;
 }
 if (ppe->lan) {
  ret = ppe->spec.ops->select_ethernet(ppe->spec.ctx, NULL);
  if (ret) {
   WRITE_ONCE(ppe->dead, true);
   ppe->quarantined = true;
   return ret;
  }
  dev_put(ppe->lan);
  ppe->lan = NULL;
 }
 if (ppe->wan) {
  dev_put(ppe->wan);
  ppe->wan = NULL;
 }
 ppe->block = NULL;
 ppe->slots[0] = ppe->slots[1] = 0;
 /* A policy revoke must not leave a MED-backed WAN without CPU miss delivery.
  * Physical withdrawal first makes ops->ready false; final free sets dead.
  */
 if (ppe->spec.software_transport && !ppe->dead && ppe->spec.ops->ready(ppe->spec.ctx))
  ret = mtk_ppe_native_hw_prepare_software(&ppe->hw);
 return ret;
}
static bool owns_endpoint(void *ctx, const struct net_device *dev,
                           const struct net_device_path *path)
{
 struct mtk_ppe_native_flow *ppe = ctx;
 struct mtk_ppe_mdma_endpoint endpoint = {};
 if (READ_ONCE(ppe->dead) || !path || !mtk_ppe_mdma_path_valid(path) ||
     path->dev != dev || ppe->spec.ops->modem_endpoint(ppe->spec.ctx, dev, &endpoint))
  return false;
 return endpoint.ntype == path->mtk_mdma.ntype &&
        endpoint.channel >= 0 && endpoint.channel < endpoint.channel_count &&
        endpoint.channel_count <= MTK_PPE_MDMA_CHANNELS_MAX &&
        endpoint.channel == path->mtk_mdma.chid &&
        endpoint.rx_ppe == path->mtk_mdma.ppe_idx;
}
static void flush_device(void *ctx, const struct net_device *dev)
{
 struct mtk_ppe_native_flow *ppe = ctx;
 mutex_lock(&ppe->lock);
 if (!ppe->dead && (dev == ppe->lan || dev == ppe->wan))
  stop_flows(ppe);
 mutex_unlock(&ppe->lock);
}
static void quiesce(void *ctx)
{
 struct mtk_ppe_native_flow *ppe = ctx;
 mutex_lock(&ppe->lock);
 /* free() has already stopped DMA and closed the frontend before draining
  * the resource manager. Do not reset hardware a second time here. */
 WRITE_ONCE(ppe->dead, true);
 mutex_unlock(&ppe->lock);
}
static const struct mtk_ppe_resource_ops resource_ops = {
 .owns_endpoint = owns_endpoint, .flush_dev = flush_device, .quiesce = quiesce,
};
int mtk_ppe_native_flow_create(const struct mtk_ppe_native_flow_spec *spec,
                              struct mtk_ppe_native_flow **result)
{
 struct mtk_ppe_native_flow *ppe;
 struct mtk_ppe_resource_spec resources;
 int ret;
 if (!spec || !result || *result || !spec->ops ||
     !spec->ops->ethernet_port || !spec->ops->modem_endpoint ||
     !spec->ops->ready || !spec->ops->select_ethernet)
  return -EINVAL;
 if (spec->owner)
  return -EOPNOTSUPP;
 ppe = kzalloc(sizeof(*ppe), GFP_KERNEL);
 if (!ppe)
  return -ENOMEM;
 mutex_init(&ppe->lock);
 INIT_LIST_HEAD(&ppe->flows);
 ppe->spec = *spec;
 resources = (struct mtk_ppe_resource_spec) {
  .parent = spec->hardware.dev, .owner = NULL, .ops = &resource_ops, .ctx = ppe,
 };
 ret = mtk_ppe_resources_reserve(&resources, &ppe->resources);
 if (ret)
  goto fail;
 ret = mtk_ppe_native_hw_alloc(&ppe->hw, &spec->hardware);
 if (ret) {
  /* Failed allocation has exposed no DMA; quiesce needs no adapter access. */
  ppe->hw.host.dev = NULL;
  mtk_ppe_resources_remove(ppe->resources);
  goto fail;
 }
 *result = ppe;
 return 0;
fail:
 kfree(ppe);
 return ret;
}

int mtk_ppe_native_flow_replace(struct mtk_ppe_native_flow *ppe,
                               const void *block, struct net *net,
                               const struct flow_cls_offload *flow)
{
 struct mtk_ppe_flow_request request;
 struct mtk_ppe_resource_lease *lease = NULL;
 struct mtk_ppe_mdma_endpoint endpoint = {};
 struct net_device_path_ctx path_ctx = {};
 struct net_device_path path = {};
 struct net_device *ingress = NULL, *egress, *lan, *wan;
 struct native_flow_entry *entry;
 u8 scratch[MTK_PPE_NATIVE_ENTRY_BYTES];
 int in_port, out_port, ret;
 unsigned int engine;
 /* Every refusal is counted once under its first failing stage. */
 enum mtk_ppe_native_refusal reason = MTK_PPE_REFUSED_TOPOLOGY;
 if (!ppe || !block || !net)
  return -EINVAL;
 ret = mtk_ppe_flow_rule_parse(flow, &request);
 if (ret) {
  reason = MTK_PPE_REFUSED_RULE;
  goto count;
 }
 egress = request.redirect;
 if (!net_eq(dev_net(egress), net)) {
  ret = -EXDEV;
  goto count;
 }
 dev_hold(egress);
 ingress = dev_get_by_index(net, request.ingress_ifindex);
 if (!ingress) {
  ret = -ENODEV;
  reason = MTK_PPE_REFUSED_UNAVAILABLE;
  dev_put(egress);
  goto count;
 }
 mutex_lock(&ppe->lock);
 if (ppe->dead || !ppe->spec.ops->ready(ppe->spec.ctx) ||
     (ppe->block && ppe->block != block) ||
     !netif_running(ingress) || !netif_running(egress) ||
     !netif_carrier_ok(ingress) || !netif_carrier_ok(egress)) {
  ret = -ENODEV;
  reason = MTK_PPE_REFUSED_UNAVAILABLE;
  goto unlock;
 }
 in_port = ppe->spec.ops->ethernet_port(ppe->spec.ctx, ingress);
 out_port = ppe->spec.ops->ethernet_port(ppe->spec.ctx, egress);
 if ((in_port < 1 || in_port > 2 || out_port) &&
     (out_port < 1 || out_port > 2 || in_port)) {
  ret = -EOPNOTSUPP;
  goto unlock;
 }
 lan = in_port ? ingress : egress;
 if (ppe->spec.ops->ethernet_tag) {
  ret = ppe->spec.ops->ethernet_tag(ppe->spec.ctx, lan);
  if (ret < 0)
   goto unlock;
  if (ret > 0xff) {
   ret = -EOPNOTSUPP;
   goto unlock;
  }
  request.ipv4.dsa_port_mask = ret;
 }
 wan = in_port ? egress : ingress;
 if ((ppe->lan && ppe->lan != lan) || (ppe->wan && ppe->wan != wan)) {
  ret = -EOPNOTSUPP;
  goto unlock;
 }
 rcu_read_lock();
 ret = ppe->spec.ops->modem_endpoint(ppe->spec.ctx, wan, &endpoint);
 if (!ret) {
  path_ctx.dev = wan;
  ret = mtk_ppe_mdma_path_fill(&path_ctx, &path, &endpoint);
 }
 rcu_read_unlock();
 reason = MTK_PPE_REFUSED_ENDPOINT;
 if (ret)
  goto unlock;
 ret = mtk_ppe_resources_get_flow(&path, &lease);
 if (ret)
  goto unlock;
 reason = MTK_PPE_REFUSED_TOPOLOGY;
 request.ipv4.ingress_port = in_port ? in_port : 10;
 request.ipv4.egress_port = out_port ? out_port : 10;
 request.ipv4.channel = out_port ? -1 : path.mtk_mdma.chid;
 engine = in_port ? 0 : path.mtk_mdma.ppe_idx;
 if (engine > 1) {
  ret = -EOPNOTSUPP;
  goto put_lease;
 }
 ret = mtk_ppe_ipv4_prepare(ppe->hw.host.profile, &request.ipv4, scratch, sizeof(scratch));
 if (ret) {
  reason = MTK_PPE_REFUSED_RULE;
  goto put_lease;
 }
 reason = MTK_PPE_REFUSED_DUPLICATE;
 entry = find_flow(ppe, block, flow->cookie);
 if (entry) {
  /* Repeated block callbacks must not activate the same cookie twice. */
  ret = entry->ingress == ingress && entry->egress == egress &&
        !memcmp(entry->encoded, scratch, sizeof(scratch)) ? 0 : -EEXIST;
  goto put_lease;
 }
 reason = MTK_PPE_REFUSED_FULL;
 if (ppe->count >= NATIVE_FLOW_LIMIT) {
  ret = -ENOSPC;
  goto put_lease;
 }
 reason = MTK_PPE_REFUSED_TABLE;
 entry = kzalloc(sizeof(*entry), GFP_KERNEL);
 if (!entry) {
  ret = -ENOMEM;
  goto put_lease;
 }
 if (!ppe->lan) {
  ret = ppe->spec.ops->select_ethernet(ppe->spec.ctx, lan);
  if (ret)
   goto free_entry;
  dev_hold(lan);
  dev_hold(wan);
  ppe->lan = lan;
  ppe->wan = wan;
  ppe->block = block;
 }
 ret = mtk_ppe_native_hw_start(&ppe->hw);
 if (ret)
  goto free_entry;
 ret = mtk_ppe_native_hw_commit(&ppe->hw, engine, scratch, &entry->index);
 if (ret)
  goto free_entry;
 entry->cookie = flow->cookie;
 entry->block = block;
 entry->ingress = ingress;
 entry->egress = egress;
 dev_hold(ingress);
 dev_hold(egress);
 memcpy(entry->encoded, scratch, sizeof(scratch));
 entry->engine = engine;
 entry->lastused = get_jiffies_64();
 list_add_tail(&entry->list, &ppe->flows);
 ppe->count++;
 ppe->slots[engine]++;
 ppe->accepted++;
 ret = 0;
 goto put_lease;
free_entry:
 kfree(entry);
 if (!ppe->count)
  stop_flows(ppe);
put_lease:
 mtk_ppe_resources_put(lease);
unlock:
 if (ret) {
  ppe->refused++;
  ppe->refused_by[reason]++;
 }
 mutex_unlock(&ppe->lock);
 dev_put(ingress);
 dev_put(egress);
 return ret;
count:
 mutex_lock(&ppe->lock);
 ppe->refused++;
 ppe->refused_by[reason]++;
 mutex_unlock(&ppe->lock);
 return ret;
}

int mtk_ppe_native_flow_destroy(struct mtk_ppe_native_flow *ppe,
                               const void *block, unsigned long cookie)
{
 struct native_flow_entry *entry;
 if (!ppe || !block || !cookie)
  return -EINVAL;
 mutex_lock(&ppe->lock);
 entry = find_flow(ppe, block, cookie);
 if (entry)
  remove_flow(ppe, entry);
 mutex_unlock(&ppe->lock);
 return 0;
}
int mtk_ppe_native_flow_stats(struct mtk_ppe_native_flow *ppe,
                             const void *block, unsigned long cookie,
                             struct flow_stats *stats)
{
 struct native_flow_entry *entry;
 u64 bytes = 0, packets = 0;
 int ret = -ENOENT;
 if (!ppe || !block || !cookie || !stats)
  return -EINVAL;
 mutex_lock(&ppe->lock);
 entry = find_flow(ppe, block, cookie);
 if (ppe->dead)
  ret = -EIO;
 if (!ppe->dead && entry) {
  ret = mtk_ppe_native_hw_stats(&ppe->hw, entry->engine, entry->index, &bytes, &packets);
  if (!ret) {
   ppe->bytes[entry->engine] += bytes;
   ppe->packets[entry->engine] += packets;
   ppe->last_poll[entry->engine] = get_jiffies_64();
   if (bytes || packets)
    entry->lastused = get_jiffies_64();
   flow_stats_update(stats, bytes, packets, 0, entry->lastused, FLOW_ACTION_HW_STATS_DELAYED);
  } else if (ret == -ENOENT) {
   /* The engine no longer holds this entry bound (it ages out or retires
    * entries itself). That flow leaves hardware; it is not an engine fault.
    * Observed 9 Dec 2026 (ER701): treating it as one killed the engine
    * after 18 h with hw_faults 0, leaving every flow in software. */
   remove_flow(ppe, entry);
   ppe->retired++;
  } else {
   WRITE_ONCE(ppe->dead, true);
   stop_flows(ppe);
  }
 }
 mutex_unlock(&ppe->lock);
 return ret;
}
int mtk_ppe_native_flow_status(struct mtk_ppe_native_flow *ppe,
                               const struct net_device *dev,
                               struct mtk_ppe_native_flow_status *status)
{
 struct native_flow_entry *entry;
 if (!ppe || !status)
  return -EINVAL;
 mutex_lock(&ppe->lock);
 *status = (struct mtk_ppe_native_flow_status) {
  .accepted = ppe->accepted, .refused = ppe->refused, .retired = ppe->retired,
  .faults = ppe->hw.faults, .table_entries = ppe->hw.host.profile->entries,
  .flow_limit = NATIVE_FLOW_LIMIT, .enabled = ppe->hw.enabled,
  .dma_safe = ppe->hw.dma_safe, .dead = ppe->dead,
  .quarantined = ppe->quarantined,
  .related = dev && (ppe->lan == dev || ppe->wan == dev),
 };
 memcpy(status->bytes, ppe->bytes, sizeof(status->bytes));
 memcpy(status->packets, ppe->packets, sizeof(status->packets));
 memcpy(status->last_poll, ppe->last_poll, sizeof(status->last_poll));
 memcpy(status->slots, ppe->slots, sizeof(status->slots));
 memcpy(status->refused_by, ppe->refused_by, sizeof(status->refused_by));
 list_for_each_entry(entry, &ppe->flows, list)
  status->active[entry->engine]++;
 mutex_unlock(&ppe->lock);
 return 0;
}
void mtk_ppe_native_flow_flush_block(struct mtk_ppe_native_flow *ppe, const void *block)
{
 if (!ppe)
  return;
 mutex_lock(&ppe->lock);
 if (!ppe->dead && ppe->block == block)
  stop_flows(ppe);
 mutex_unlock(&ppe->lock);
}
int mtk_ppe_native_flow_pause(struct mtk_ppe_native_flow *ppe)
{
 int ret;
 if (!ppe)
  return -EINVAL;
 mutex_lock(&ppe->lock);
 ret = ppe->quarantined ? -EBUSY : stop_flows(ppe);
 mutex_unlock(&ppe->lock);
 return ret;
}
int mtk_ppe_native_flow_prepare_software(struct mtk_ppe_native_flow *ppe)
{
 int ret = 0;
 if (!ppe)
  return -EINVAL;
 mutex_lock(&ppe->lock);
 if (ppe->dead || ppe->quarantined)
  ret = -EIO;
 else if (ppe->spec.software_transport) {
  if (!ppe->spec.ops->ready(ppe->spec.ctx))
   ret = -ENODEV;
  else
   ret = mtk_ppe_native_hw_prepare_software(&ppe->hw);
 }
 mutex_unlock(&ppe->lock);
 return ret;
}
int mtk_ppe_native_flow_free(struct mtk_ppe_native_flow *ppe)
{
 int ret;
 if (!ppe)
  return 0;
 mutex_lock(&ppe->lock);
 WRITE_ONCE(ppe->dead, true);
 ret = ppe->quarantined ? -EBUSY : stop_flows(ppe);
 /* The frontend is drained and DMA is stopped. Free while the parent and
  * exclusive reservation still exist; a refused free must retain exclusivity.
  */
 if (!ret)
  ret = mtk_ppe_native_hw_free(&ppe->hw);
 if (ret)
  ppe->quarantined = true;
 mutex_unlock(&ppe->lock);
 if (ret) {
  int drain = mtk_ppe_resources_quarantine(ppe->resources);
  return drain ? drain : ret;
 }
 /* Never hold flow lock or RTNL while the resource manager drains leases. */
 mtk_ppe_resources_remove(ppe->resources);
 kfree(ppe);
 return 0;
}
