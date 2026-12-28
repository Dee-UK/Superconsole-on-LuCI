/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SC_MTK_PPE_MDMA_TX_H
#define _SC_MTK_PPE_MDMA_TX_H

#include <linux/errno.h>
#include <linux/types.h>
#include <linux/mtk_ppe_mdma_path.h>

/* Destination-word contract v1. Formats are reusable hardware layouts, not
 * device-name dispatch. Ring 0/type 0 are the initial bounded subset. The host
 * must independently validate ring/channel ownership and the caller must hold
 * its resource lease; formatting is never nft FLOW_CLS_REPLACE/bind authority.
 */
#define MTK_PPE_MDMA_TX_CONTRACT_VERSION 1

enum mtk_ppe_mdma_tx_format {
	MTK_PPE_MDMA_TX_V1_EXTENDED = 1,
	MTK_PPE_MDMA_TX_V2 = 2,
};

struct mtk_ppe_mdma_tx_words {
	u32 ib2;
	u16 minfo;
	u16 winfo;
};

/* Host-value words only: no entry stride/offset, endianness conversion, table
 * pointer, MMIO or packet access. The future FOE writer must place these in its
 * independently verified entry layout. Seed QoS, MIB, DSCP and reserved fields
 * remain caller-owned policy; destination/ring/accounting-group fields are
 * replaced, multicast/PCPL cleared, and stale wireless information removed.
 */
static inline int
mtk_ppe_mdma_tx_encode(enum mtk_ppe_mdma_tx_format format, u32 ib2_seed,
		       int ntype, int channel, int dma_ring,
		       struct mtk_ppe_mdma_tx_words *words)
{
	u32 clear, value;

	if (!words)
		return -EINVAL;
	*words = (struct mtk_ppe_mdma_tx_words) {};
	if (ntype != MTK_PPE_MDMA_MODEM_TYPE || dma_ring != 0)
		return -EOPNOTSUPP;
	if (channel < 0 || channel >= MTK_PPE_MDMA_CHANNELS_MAX)
		return -ERANGE;

	switch (format) {
	case MTK_PPE_MDMA_TX_V1_EXTENDED:
		/* Destination 10: low three port bits at 5, high port bit at 14.
		 * DR_IDX 15..16 = 0, FDR_EN 17 = 1, accounting group 18..23 = 10.
		 */
		clear = (7U << 5) | (1U << 8) | (1U << 9) | (1U << 14) |
			(3U << 15) | (1U << 17) | (63U << 18);
		value = (2U << 5) | (1U << 14) | (1U << 17) | (10U << 18);
		break;
	case MTK_PPE_MDMA_TX_V2:
		/* Destination 10 at 9..12, DR_IDX 17..18 = 0, FDR_EN 19 = 1,
		 * accounting group 20..23 = 10. MCAST/PCPL 13/14 remain clear.
		 */
		clear = (15U << 9) | (1U << 13) | (1U << 14) |
			(3U << 17) | (1U << 19) | (15U << 20);
		value = (10U << 9) | (1U << 19) | (10U << 20);
		break;
	default:
		return -EOPNOTSUPP;
	}
	words->ib2 = (ib2_seed & ~clear) | value;
	/* FOE transmit MINFO uses marker bit 15, type 12..14, channel 4..11.
	 * It is not the copied receive descriptor's minfo/type bitfield layout.
	 * Type zero and bounded channel do not need truncating masks.
	 */
	words->minfo = (1U << 15) | (channel << 4);
	return 0;
}
#endif
