/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SC_MTK_PPE_NATIVE_ETH_H
#define _SC_MTK_PPE_NATIVE_ETH_H
#include <linux/device.h>
#include <linux/netdevice.h>
#include <linux/regmap.h>
#include <net/pkt_cls.h>

struct mtk_ppe_native_eth;
enum mtk_ppe_native_soc {
 MTK_PPE_NATIVE_MT6890 = 0,
 MTK_PPE_NATIVE_MT6990,
};
struct mtk_ppe_eth_route_state {
 u32 saved_unicast;
 bool active;
};
/* Internal built-in Ethernet host contract v3. The native driver retains its
 * existing resources and authenticates actual MAC private data. No interface
 * name or board identity is an authority. Route callbacks alter only the owned
 * unicast forwarding selector and preserve all other register fields.
 */
struct mtk_ppe_native_eth_ops {
 int (*ethernet_port)(void *ctx, const struct net_device *dev);
 bool (*host_ready)(void *ctx);
 int (*validate_route)(void *ctx, const struct net_device *dev);
 int (*route)(void *ctx, const struct net_device *dev, bool enable,
              struct mtk_ppe_eth_route_state *state);
 /* Optional for direct-only hosts: zero direct, positive one-bit MTK tag,
  * negative for unsupported topology. Called with the LAN reference held. */
 int (*ethernet_tag)(void *ctx, const struct net_device *dev);
};
struct mtk_ppe_native_eth_spec {
 struct device *dev;
 void __iomem *fe;
 size_t fe_bytes;
 struct regmap *ethsys;
 enum mtk_ppe_native_soc soc;
 const struct mtk_ppe_native_eth_ops *ops;
 void *ctx;
 bool software_transport; /* selectable native MED CPU-delivery baseline */
};
/* Standard read-only ethtool -S diagnostics, shared by both host layouts.
 * Directional bytes/packets are cached actual native MIB deltas, not estimates
 * or independently destructive counter reads. Last polls are 64-bit jiffies.
 */
enum mtk_ppe_native_stat {
 MTK_NATIVE_PRESENT, MTK_NATIVE_READY, MTK_NATIVE_ENABLED, MTK_NATIVE_DMA_SAFE,
 MTK_NATIVE_DEAD, MTK_NATIVE_QUARANTINED,
 MTK_NATIVE_ACTIVE_UP, MTK_NATIVE_ACTIVE_DOWN,
 MTK_NATIVE_SLOTS_UP, MTK_NATIVE_SLOTS_DOWN,
 MTK_NATIVE_TABLE_ENTRIES, MTK_NATIVE_FLOW_LIMIT,
 MTK_NATIVE_ACCEPTED, MTK_NATIVE_REFUSED,
 MTK_NATIVE_BYTES_UP, MTK_NATIVE_BYTES_DOWN,
 MTK_NATIVE_PACKETS_UP, MTK_NATIVE_PACKETS_DOWN,
 MTK_NATIVE_LAST_POLL_UP, MTK_NATIVE_LAST_POLL_DOWN,
 MTK_NATIVE_HW_FAULTS, MTK_NATIVE_REVOKES,
 MTK_NATIVE_MED_READY, MTK_NATIVE_MED_GENERATION,
 MTK_NATIVE_MED_CONSUMED, MTK_NATIVE_MED_DROPPED,
 MTK_NATIVE_MED_UNAVAILABLE, MTK_NATIVE_MED_BAD_INDEX,
 MTK_NATIVE_MED_TIMEOUTS, MTK_NATIVE_MED_FAULTED,
 MTK_NATIVE_REFUSED_RULE, MTK_NATIVE_REFUSED_UNAVAILABLE,
 MTK_NATIVE_REFUSED_TOPOLOGY, MTK_NATIVE_REFUSED_ENDPOINT,
 MTK_NATIVE_REFUSED_DUPLICATE, MTK_NATIVE_REFUSED_FULL,
 MTK_NATIVE_REFUSED_TABLE, MTK_NATIVE_RETIRED,
 MTK_NATIVE_STAT_COUNT,
};
void mtk_ppe_native_eth_stats(struct mtk_ppe_native_eth *host, u64 *data);
int mtk_ppe_native_eth_create(const struct mtk_ppe_native_eth_spec *spec,
                             struct mtk_ppe_native_eth **result);
int mtk_ppe_native_eth_setup(struct mtk_ppe_native_eth *host,
                            struct net_device *dev, enum tc_setup_type type,
                            void *type_data);
/* Before reset, clocks, DMA, link, MTU, identity or transport ownership changes.
 * Never call recursively from a host operation or while holding a worker lock.
 */
int mtk_ppe_native_eth_revoke(struct mtk_ppe_native_eth *host);
/* Resource withdrawal differs from policy revocation: stop the baseline before
 * the host resets/gates DMA/clocks. Resume only after those resources are live.
 */
int mtk_ppe_native_eth_pause(struct mtk_ppe_native_eth *host);
int mtk_ppe_native_eth_resume(struct mtk_ppe_native_eth *host);
/* Stop is single-owner, without RTNL/worker locks; put only after all driver's
 * setup entrypoints are withdrawn. Late native releases retain their own FT
 * context. A failed DMA stop permanently retains the quarantined reservation.
 */
int mtk_ppe_native_eth_stop(struct mtk_ppe_native_eth *host);
void mtk_ppe_native_eth_put(struct mtk_ppe_native_eth *host);
#endif
