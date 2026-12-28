/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SC_MTK_PPE_NATIVE_HW_H
#define _SC_MTK_PPE_NATIVE_HW_H
#include <linux/device.h>
#include <linux/dma-mapping.h>
#include <linux/regmap.h>
#include <linux/mtk_ppe_ipv4.h>

struct mtk_ppe_native_host {
 struct device *dev;
 void __iomem *fe;
 size_t fe_bytes;
 struct regmap *ethsys;
 const struct mtk_ppe_profile *profile;
 void *ctx;
 /* Ethernet forwarding only. Never manipulate PPE or modem-owned rings here.
  * true routes the owned Ethernet DMA ingress through PPE; false restores the
  * exact saved software path. Must be idempotent and callable without RTNL.
  */
 int (*route_ethernet)(void *ctx, bool enable);
};
struct mtk_ppe_native_bank {
 u8 *foe;
 void *mib;
 dma_addr_t foe_dma, mib_dma;
 unsigned long *used;
};
struct mtk_ppe_native_hw {
 struct mtk_ppe_native_host host;
 struct mtk_ppe_native_bank bank[2];
 bool enabled;
 bool dma_exposed;
 bool dma_safe;
 u64 faults;
};
/* hw must be zero-initialized before allocation. Backend mutex held for every
 * hardware/table operation. Allocation precedes
 * activation. These functions are called only after native provider ownership,
 * host/transport readiness and (for commit) nft replacement authority checks.
 */
int mtk_ppe_native_hw_alloc(struct mtk_ppe_native_hw *hw,
                          const struct mtk_ppe_native_host *host);
int mtk_ppe_native_hw_start(struct mtk_ppe_native_hw *hw);
/* Publish empty tables and CPU-only miss delivery, without routing LAN ingress
 * into PPE or granting any flow. Caller owns live host clocks and serialization.
 */
int mtk_ppe_native_hw_prepare_software(struct mtk_ppe_native_hw *hw);
int mtk_ppe_native_hw_stop(struct mtk_ppe_native_hw *hw);
/* Refuses to free DMA memory while hardware may still reference it. */
int mtk_ppe_native_hw_free(struct mtk_ppe_native_hw *hw);
int mtk_ppe_native_hw_commit(struct mtk_ppe_native_hw *hw, unsigned int engine,
                           const u8 entry[96], u16 *index);
void mtk_ppe_native_hw_invalidate(struct mtk_ppe_native_hw *hw,
                                unsigned int engine, u16 index);
int mtk_ppe_native_hw_stats(struct mtk_ppe_native_hw *hw, unsigned int engine,
                          u16 index, u64 *bytes, u64 *packets);
#endif
