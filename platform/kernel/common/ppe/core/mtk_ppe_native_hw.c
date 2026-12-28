// SPDX-License-Identifier: GPL-2.0-only
#include <linux/bitmap.h>
#include <linux/delay.h>
#include <linux/dma-map-ops.h>
#include <linux/io.h>
#include <linux/iopoll.h>
#include <linux/slab.h>
#include "mtk_ppe_native_hw.h"

/* Common PPE register offsets; the SoC profile supplies the engine bases. */
#define PPE_GLO_CFG 0x200
#define PPE_FLOW_CFG 0x204
#define PPE_IP_PROTO_CHK 0x208
#define PPE_TB_CFG 0x21c
#define PPE_TB_BASE 0x220
#define PPE_BIND_RATE 0x228
#define PPE_KEEPALIVE 0x234
#define PPE_UNBIND_AGE 0x238
#define PPE_BIND_AGE0 0x23c
#define PPE_BIND_AGE1 0x240
#define PPE_HASH_SEED 0x244
#define PPE_CPU_PORT 0x248
#define PPE_CPU_PORT1 0x24c
#define PPE_CACHE 0x320
#define PPE_MIB_CFG 0x334
#define PPE_MIB_BASE 0x338
#define PPE_MIB_SERIAL 0x33c
#define PPE_MIB_R0 0x340
#define PPE_MIB_CACHE 0x350
#define PPE_SBW 0x374
#define PPE_ENABLE BIT(0)
#define PPE_BUSY BIT(31)
#define PPE_MIB_REQUEST BIT(16)
#define PPE_STATE GENMASK(29, 28)
#define PPE_BOUND (2U << 28)
#define PPE_WAYS 4

static void __iomem *ppe_reg(struct mtk_ppe_native_hw *hw, unsigned int engine, u32 reg)
{
 return hw->host.fe + hw->host.profile->ppe_offset[engine] + reg;
}
static void ppe_write(struct mtk_ppe_native_hw *hw, unsigned int engine, u32 reg, u32 value)
{
 writel(value, ppe_reg(hw, engine, reg));
}
static u32 ppe_read(struct mtk_ppe_native_hw *hw, unsigned int engine, u32 reg)
{
 return readl(ppe_reg(hw, engine, reg));
}
static void ppe_cache(struct mtk_ppe_native_hw *hw, unsigned int engine, bool enable)
{
 /* Toggle the source-defined cache-clear command, then publish enable state. */
 ppe_write(hw, engine, PPE_CACHE, BIT(9));
 ppe_write(hw, engine, PPE_CACHE, enable ? BIT(0) : 0);
 ppe_read(hw, engine, PPE_CACHE);
}
static int ppe_idle(struct mtk_ppe_native_hw *hw, unsigned int engine)
{
 u32 value;
 return readl_poll_timeout(ppe_reg(hw, engine, PPE_GLO_CFG), value,
                           !(value & PPE_BUSY), 10, 100000);
}
static int ppe_reset(struct mtk_ppe_native_hw *hw)
{
 const struct mtk_ppe_profile *p = hw->host.profile;
 int ret;
 ret = regmap_update_bits(hw->host.ethsys, p->reset_reg, p->reset_mask, p->reset_mask);
 if (ret)
  return ret;
 usleep_range(1000, 2000);
 ret = regmap_update_bits(hw->host.ethsys, p->reset_reg, p->reset_mask, 0);
 if (ret)
  return ret;
 usleep_range(1000, 2000);
 return ppe_idle(hw, 0) ?: ppe_idle(hw, 1);
}
static size_t foe_bytes(const struct mtk_ppe_native_hw *hw)
{
 return (size_t)hw->host.profile->entries * hw->host.profile->entry_bytes;
}
static size_t mib_bytes(const struct mtk_ppe_native_hw *hw)
{
 return (size_t)hw->host.profile->entries * hw->host.profile->mib_bytes;
}
int mtk_ppe_native_hw_free(struct mtk_ppe_native_hw *hw)
{
 unsigned int i;
 if (hw->dma_exposed && !hw->dma_safe)
  return -EBUSY;
 for (i = 0; i < 2; i++) {
  struct mtk_ppe_native_bank *b = &hw->bank[i];
  if (b->foe)
   dma_free_coherent(hw->host.dev, foe_bytes(hw), b->foe, b->foe_dma);
  if (b->mib)
   dma_free_coherent(hw->host.dev, mib_bytes(hw), b->mib, b->mib_dma);
  bitmap_free(b->used);
  memset(b, 0, sizeof(*b));
 }
 hw->dma_exposed = false;
 return 0;
}
int mtk_ppe_native_hw_alloc(struct mtk_ppe_native_hw *hw,
                          const struct mtk_ppe_native_host *host)
{
 unsigned int i;
 int ret = -ENOMEM;
 if (!hw || !host || !host->dev || !host->fe || !host->ethsys ||
     !host->route_ethernet || !mtk_ppe_profile_valid(host->profile))
  return -EINVAL;
 if (host->fe_bytes <= host->profile->ppe_offset[1] + PPE_SBW + sizeof(u32))
  return -EINVAL;
 /* A coherent Ethernet DT must not silently make non-snooping PPE allocations
  * cacheable. This trial requires the observed non-coherent host DMA domain.
  */
 if (dev_is_dma_coherent(host->dev))
  return -EOPNOTSUPP;
 if (hw->bank[0].foe || hw->bank[1].foe || hw->bank[0].mib || hw->bank[1].mib)
  return -EBUSY;
 memset(hw, 0, sizeof(*hw));
 hw->host = *host;
 hw->dma_safe = true;
 for (i = 0; i < 2; i++) {
  struct mtk_ppe_native_bank *b = &hw->bank[i];
  b->used = bitmap_zalloc(host->profile->entries, GFP_KERNEL);
  b->foe = dma_alloc_coherent(host->dev, foe_bytes(hw), &b->foe_dma, GFP_KERNEL);
  b->mib = dma_alloc_coherent(host->dev, mib_bytes(hw), &b->mib_dma, GFP_KERNEL);
  if (!b->used || !b->foe || !b->mib)
   goto fail;
  /* The retained table registers have no admitted high-address register. */
  if (b->foe_dma > DMA_BIT_MASK(32) - (foe_bytes(hw) - 1) ||
      b->mib_dma > DMA_BIT_MASK(32) - (mib_bytes(hw) - 1)) {
   ret = -ERANGE;
   goto fail;
  }
  memset(b->foe, 0, foe_bytes(hw));
  memset(b->mib, 0, mib_bytes(hw));
 }
 return 0;
fail:
 mtk_ppe_native_hw_free(hw);
 return ret;
}
int mtk_ppe_native_hw_stop(struct mtk_ppe_native_hw *hw)
{
 unsigned int i, n;
 int ret = 0, route_ret;
 if (!hw->host.dev)
  return -ENODEV;
 /* Stop new Ethernet ingress first. Modem-owned descriptors/rings are never
  * reset here. A policy-only revoke rearms empty CPU delivery in the engine;
  * physical clock/reset withdrawal and final teardown leave it stopped.
  */
 route_ret = hw->host.route_ethernet(hw->host.ctx, false);
 hw->enabled = false;
 if (!hw->dma_exposed)
  return route_ret;
 for (i = 0; i < 2; i++) {
  for (n = 0; n < hw->host.profile->entries; n++)
   WRITE_ONCE(*(__le32 *)(hw->bank[i].foe + n * 96), 0);
  dma_wmb();
  ppe_cache(hw, i, false);
  ppe_write(hw, i, PPE_GLO_CFG, 0);
  ppe_write(hw, i, PPE_FLOW_CFG, 0);
  ppe_write(hw, i, PPE_TB_CFG, 0);
  if (ppe_idle(hw, i))
   ret = -ETIMEDOUT;
 }
 /* A successful PPE-only reset closes late table/MIB references before free.
  * Never free potentially reachable DMA memory on reset/idle failure.
  */
 if (ppe_reset(hw))
  ret = -ETIMEDOUT;
 for (i = 0; i < 2; i++) {
  ppe_write(hw, i, PPE_MIB_CFG, 0);
  ppe_write(hw, i, PPE_MIB_CACHE, 0);
  if (!ret) {
   ppe_write(hw, i, PPE_TB_BASE, 0);
   ppe_write(hw, i, PPE_MIB_BASE, 0);
  }
 }
 hw->dma_safe = !ret;
 if (ret || route_ret)
  hw->faults++;
 return ret ?: route_ret;
}
int mtk_ppe_native_hw_prepare_software(struct mtk_ppe_native_hw *hw)
{
 const struct mtk_ppe_profile *p = hw->host.profile;
 unsigned int i;
 u32 cfg;
 int ret;
 if (hw->enabled)
  return 0;
 if (hw->faults)
  return -EIO;
 if (!p || !hw->bank[0].foe || !hw->bank[1].foe || !hw->dma_safe)
  return -ENODEV;
 ret = hw->host.route_ethernet(hw->host.ctx, false);
 if (ret)
  return ret;
 ret = ppe_reset(hw);
 if (ret) {
  /* Do not repeatedly reset a failed baseline on later readiness events. */
  hw->faults++;
  return ret;
 }
 /* No autonomous entry construction or binding: misses are forwarded to CPU.
  * Only IPv4 NAPT lookup is enabled; fragment/IPv6/tunnel/WED paths stay off.
  * Ageing is controlled by the native flowtable's destroy/timeout lifecycle.
  */
 cfg = 4U | (2U << 4) | (1U << 14) | p->table_config_extra;
 for (i = 0; i < 2; i++) {
  struct mtk_ppe_native_bank *b = &hw->bank[i];
  memset(b->foe, 0, foe_bytes(hw));
  memset(b->mib, 0, mib_bytes(hw));
  bitmap_zero(b->used, p->entries);
  dma_wmb();
  hw->dma_exposed = true;
  hw->dma_safe = false;
  ppe_write(hw, i, PPE_TB_BASE, lower_32_bits(b->foe_dma));
  ppe_write(hw, i, PPE_MIB_BASE, lower_32_bits(b->mib_dma));
  ppe_write(hw, i, PPE_TB_CFG, cfg);
  ppe_write(hw, i, PPE_HASH_SEED, 0x12345678);
  ppe_write(hw, i, PPE_IP_PROTO_CHK, 0xffff);
  ppe_write(hw, i, PPE_FLOW_CFG, BIT(13));
  ppe_write(hw, i, PPE_BIND_RATE, 0xffff);
  ppe_write(hw, i, PPE_KEEPALIVE, 0);
  ppe_write(hw, i, PPE_UNBIND_AGE, 0);
  ppe_write(hw, i, PPE_BIND_AGE0, 0);
  ppe_write(hw, i, PPE_BIND_AGE1, 0);
  ppe_write(hw, i, PPE_CPU_PORT, 0);
  ppe_write(hw, i, PPE_CPU_PORT1, p->default_cpu_port1);
  ppe_write(hw, i, PPE_SBW, 0x7f);
  ppe_write(hw, i, PPE_MIB_CFG, BIT(0) | BIT(1));
  ppe_write(hw, i, PPE_MIB_CACHE, BIT(0));
  ppe_cache(hw, i, true);
  ppe_write(hw, i, PPE_GLO_CFG, PPE_ENABLE | BIT(2) | BIT(3) | BIT(7));
 }
 hw->enabled = true;
 return 0;
}
int mtk_ppe_native_hw_start(struct mtk_ppe_native_hw *hw)
{
 int ret = mtk_ppe_native_hw_prepare_software(hw);
 if (ret)
  return ret;
 /* Empty baseline tables do not authorize Ethernet interception. A validated
  * nft replacement selects its LAN before reaching this flow-only operation.
  */
 ret = hw->host.route_ethernet(hw->host.ctx, true);
 if (ret) {
  mtk_ppe_native_hw_stop(hw);
  return ret;
 }
 return 0;
}
int mtk_ppe_native_hw_commit(struct mtk_ppe_native_hw *hw, unsigned int engine,
                           const u8 entry[96], u16 *index)
{
 struct mtk_ppe_ipv4_tuple tuple;
 struct mtk_ppe_native_bank *b;
 unsigned int slot, first, selected = MTK_PPE_NATIVE_ENTRIES;
 u32 ib1;
 u8 *target;
 if (!hw->enabled || engine >= 2 || !index || !entry)
  return -EINVAL;
 ib1 = get_unaligned_le32(entry);
 if ((ib1 & PPE_STATE) != (1U << 28) || (ib1 & (BIT(30) | BIT(31))))
  return -EINVAL;
 if (hw->host.profile->format == MTK_PPE_MDMA_TX_V1_EXTENDED ?
     ((ib1 >> 25) & 7) : ((ib1 >> 23) & 31))
  return -EOPNOTSUPP;
 tuple.src = get_unaligned_le32(entry + 4);
 tuple.dst = get_unaligned_le32(entry + 8);
 tuple.dport = get_unaligned_le16(entry + 12);
 tuple.sport = get_unaligned_le16(entry + 14);
 first = mtk_ppe_ipv4_hash(&tuple);
 b = &hw->bank[engine];
 for (slot = first; slot < first + PPE_WAYS; slot++) {
  u8 *candidate_entry = b->foe + slot * 96;
  if (!test_bit(slot, b->used)) {
   if (selected == MTK_PPE_NATIVE_ENTRIES)
    selected = slot;
  } else if ((get_unaligned_le32(candidate_entry) & PPE_STATE) == PPE_BOUND &&
             !memcmp(candidate_entry + 4, entry + 4, 12)) {
   return -EEXIST;
  }
 }
 if (selected == MTK_PPE_NATIVE_ENTRIES)
  return -ENOSPC;
 slot = selected;
 target = b->foe + slot * 96;
 /* Deleted slots stay quarantined until a verified engine stop/reset. This
  * bounded trial never aliases late packets/counters to a reused tuple. Bucket
  * exhaustion refuses the offload and keeps native software forwarding.
  */
 set_bit(slot, b->used);
 memcpy(target + 4, entry + 4, 92);
 dma_wmb();
 ib1 = mtk_ppe_ipv4_bind_word(hw->host.profile, entry, readl(hw->host.fe + 0x10));
 WRITE_ONCE(*(__le32 *)target, cpu_to_le32(ib1));
 dma_wmb();
 ppe_cache(hw, engine, true);
 *index = slot;
 return 0;
}
void mtk_ppe_native_hw_invalidate(struct mtk_ppe_native_hw *hw,
                                unsigned int engine, u16 index)
{
 if (!hw->enabled || engine >= 2 || index >= hw->host.profile->entries ||
     !test_bit(index, hw->bank[engine].used))
  return;
 WRITE_ONCE(*(__le32 *)(hw->bank[engine].foe + index * 96), 0);
 dma_wmb();
 ppe_cache(hw, engine, true);
}
int mtk_ppe_native_hw_stats(struct mtk_ppe_native_hw *hw, unsigned int engine,
                          u16 index, u64 *bytes, u64 *packets)
{
 u32 value, words[4] = {};
 unsigned int i;
 if (!bytes || !packets)
  return -EINVAL;
 *bytes = 0;
 *packets = 0;
 if (!hw->enabled || engine >= 2 || index >= hw->host.profile->entries ||
     !test_bit(index, hw->bank[engine].used))
  return -ENOENT;
 if ((get_unaligned_le32(hw->bank[engine].foe + index * 96) & PPE_STATE) != PPE_BOUND)
  return -ENOENT;
 ppe_write(hw, engine, PPE_MIB_SERIAL, index | PPE_MIB_REQUEST);
 if (readl_poll_timeout(ppe_reg(hw, engine, PPE_MIB_SERIAL), value,
                         !(value & PPE_MIB_REQUEST), 1, 1000)) {
  hw->faults++;
  mtk_ppe_native_hw_stop(hw);
  return -ETIMEDOUT;
 }
 for (i = 0; i < (hw->host.profile->mib_counter_bits == 48 ? 3 : 4); i++)
  words[i] = ppe_read(hw, engine, PPE_MIB_R0 + 4 * i);
 mtk_ppe_mib_decode(hw->host.profile, words, bytes, packets);
 return 0;
}
