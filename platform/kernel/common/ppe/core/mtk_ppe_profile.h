/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SC_MTK_PPE_PROFILE_H
#define _SC_MTK_PPE_PROFILE_H

#include <linux/types.h>
#include <linux/mtk_ppe_mdma_tx.h>

/* Hardware contract v1: source-backed trial parameters, not hardware acceptance.
 * The common backend is the only PPE register/table writer. Host adapters own
 * clocks/reset ordering, Ethernet DMA and modem transport. No MED ring is owned
 * or allocated by this interface. All table addresses must fit 32 bits.
 */
#define MTK_PPE_PROFILE_CONTRACT_VERSION 1
#define MTK_PPE_NATIVE_ENTRIES 16384U
#define MTK_PPE_NATIVE_ENTRY_BYTES 96U

struct mtk_ppe_profile {
	const char *name;
	u32 ppe_offset[2];
	u32 mdma_offset;
	u32 reset_reg;
	u32 reset_mask;
	u32 default_cpu_port1;
	u32 table_config_extra;
	u16 entries;
	u8 entry_bytes;
	u8 mib_bytes;
	u8 timestamp_bits;
	u8 vlan_shift;
	u8 vlan_tag_bit;
	u8 cache_bit;
	u8 ttl_bit;
	u8 mib_bit;
	u8 source_port_shift; /* zero means absent */
	u8 mib_counter_bits; /* 48-byte/40-packet or 64/64 */
	bool entry_80b;
	enum mtk_ppe_mdma_tx_format format;
};

/* Named SoC data is selected by the host, never by a router model or interface
 * name. ENTRY_80B remains clear for the retained extended 96-byte layouts.
 */
static const struct mtk_ppe_profile mtk_ppe_profile_mt6890 = {
	.name = "mt6890", .ppe_offset = { 0xc00, 0x1000 },
	.mdma_offset = 0x4000, .reset_reg = 0x34, .reset_mask = 1U << 31,
	.default_cpu_port1 = 0x0e7bb777,
	.entries = MTK_PPE_NATIVE_ENTRIES, .entry_bytes = MTK_PPE_NATIVE_ENTRY_BYTES,
	.mib_bytes = 16, .timestamp_bits = 14,
	.vlan_shift = 16, .vlan_tag_bit = 20, .cache_bit = 22, .ttl_bit = 24,
	.mib_bit = 10, .mib_counter_bits = 48,
	.format = MTK_PPE_MDMA_TX_V1_EXTENDED,
};

static const struct mtk_ppe_profile mtk_ppe_profile_mt6990 = {
	.name = "mt6990", .ppe_offset = { 0x2000, 0x2400 },
	.mdma_offset = 0x5400, .reset_reg = 0x34, .reset_mask = 1U << 31,
	.default_cpu_port1 = 0x0e7bb777, .table_config_extra = (1U << 20) | (1U << 24),
	.entries = MTK_PPE_NATIVE_ENTRIES, .entry_bytes = MTK_PPE_NATIVE_ENTRY_BYTES,
	.mib_bytes = 16, .timestamp_bits = 8,
	.vlan_shift = 14, .vlan_tag_bit = 18, .cache_bit = 20, .ttl_bit = 22,
	.mib_bit = 15, .source_port_shift = 8, .mib_counter_bits = 64,
	.format = MTK_PPE_MDMA_TX_V2,
};

#endif
