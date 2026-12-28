/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SC_MTK_PPE_NATIVE_FLOW_H
#define _SC_MTK_PPE_NATIVE_FLOW_H
#include <linux/mtk_ppe_mdma_path.h>
#include <net/flow_offload.h>
#include "mtk_ppe_native_hw.h"

struct net;
struct module;
struct mtk_ppe_native_flow;
/* Internal native flow-engine contract v5. First trial supports built-in owners.
 * These immutable operations authenticate actual drivers/resources, never names
 * or caller-supplied channel values. modem_endpoint runs under RCU and cannot
 * sleep. select_ethernet records the authenticated sole LAN MAC before routing
 * is enabled; NULL clears it only after verified hardware stop.
 */
struct mtk_ppe_native_flow_ops {
 int (*ethernet_port)(void *ctx, const struct net_device *dev);
 int (*modem_endpoint)(void *ctx, const struct net_device *dev,
                       struct mtk_ppe_mdma_endpoint *endpoint);
 bool (*ready)(void *ctx);
 int (*select_ethernet)(void *ctx, struct net_device *dev);
 /* Optional for direct-only hosts: zero direct, positive one-bit MTK tag,
  * negative for unsupported topology. Called with the LAN reference held. */
 int (*ethernet_tag)(void *ctx, const struct net_device *dev);
};
struct mtk_ppe_native_flow_spec {
 struct mtk_ppe_native_host hardware;
 const struct mtk_ppe_native_flow_ops *ops;
 void *ctx;
 struct module *owner; /* first-trial admission requires NULL/built-in */
 bool software_transport; /* empty-table CPU delivery independent of FT grants */
};
/* Cached native accounting only: no diagnostic reader consumes a clear-on-read
 * MIB. Direction 0 is Ethernet -> cellular, direction 1 is cellular -> Ethernet.
 * related compares retained endpoint identity, including after driver withdrawal
 * makes a fresh endpoint-authentication call fail. No pointer is exposed.
 */
/* Each refused offer is counted once, under the first stage that refused it:
 * RULE the flow shape/encoding is unsupported; UNAVAILABLE the engine or an
 * interface is not ready; TOPOLOGY not the one authenticated LAN/cellular
 * pair; ENDPOINT modem path or lease refused; DUPLICATE a cookie re-offered
 * with different content; FULL the flow limit; TABLE allocation, start or
 * commit failed. retired counts entries the hardware no longer held bound
 * when their statistics were read (the flow returns to software). */
enum mtk_ppe_native_refusal {
 MTK_PPE_REFUSED_RULE, MTK_PPE_REFUSED_UNAVAILABLE, MTK_PPE_REFUSED_TOPOLOGY,
 MTK_PPE_REFUSED_ENDPOINT, MTK_PPE_REFUSED_DUPLICATE, MTK_PPE_REFUSED_FULL,
 MTK_PPE_REFUSED_TABLE, MTK_PPE_REFUSED_REASONS,
};
struct mtk_ppe_native_flow_status {
 u64 accepted, refused, retired, bytes[2], packets[2], last_poll[2], faults;
 u64 refused_by[MTK_PPE_REFUSED_REASONS];
 unsigned int active[2], slots[2], table_entries, flow_limit;
 bool enabled, dma_safe, dead, quarantined, related;
};
int mtk_ppe_native_flow_status(struct mtk_ppe_native_flow *ppe,
                               const struct net_device *dev,
                               struct mtk_ppe_native_flow_status *status);
int mtk_ppe_native_flow_create(const struct mtk_ppe_native_flow_spec *spec,
                              struct mtk_ppe_native_flow **result);
/* Call only from registered native FT callbacks with a live block/net lifetime,
 * in process context without RTNL. Endpoint refs/leases are acquired internally.
 * The engine does not register any callback or derive authority from RX hints.
 */
int mtk_ppe_native_flow_replace(struct mtk_ppe_native_flow *ppe,
                               const void *block, struct net *net,
                               const struct flow_cls_offload *flow);
int mtk_ppe_native_flow_destroy(struct mtk_ppe_native_flow *ppe,
                               const void *block, unsigned long cookie);
int mtk_ppe_native_flow_stats(struct mtk_ppe_native_flow *ppe,
                             const void *block, unsigned long cookie,
                             struct flow_stats *stats);
void mtk_ppe_native_flow_flush_block(struct mtk_ppe_native_flow *ppe,
                                   const void *block);
/* Pause before host clocks/DMA or modem transport ownership are withdrawn.
 * It invalidates all entries and restores software routing; no MED reset.
 */
int mtk_ppe_native_flow_pause(struct mtk_ppe_native_flow *ppe);
/* Called only with live native host/transport resources; never grants a flow. */
int mtk_ppe_native_flow_prepare_software(struct mtk_ppe_native_flow *ppe);
/* Frontend must block/drain every FT callback before free, without RTNL.
 * An unsafe DMA stop deliberately retains the engine/resource reservation;
 * caller must never kfree it or retry via a fresh overlapping provider.
 */
int mtk_ppe_native_flow_free(struct mtk_ppe_native_flow *ppe);
#endif
