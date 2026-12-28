/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SC_MTK_PPE_MDMA_ENTRY_H
#define _SC_MTK_PPE_MDMA_ENTRY_H

#include <linux/unaligned.h>
#include <linux/mtk_ppe_mdma_tx.h>

#define MTK_PPE_MDMA_ENTRY_CONTRACT_VERSION 1
#define MTK_PPE_MDMA_ENTRY_BYTES 96

/* Ordinary caller-owned staging memory only, never a live DMA/table pointer.
 * The source-backed formats share a 96-byte entry stride. Packet type bits
 * differ; only IPv4 NAPT and IPv6 five-tuple routing are represented here.
 * Other types fall back to software. No tuple, state, timestamp or unrelated
 * byte is changed. All errors leave the entire staging buffer unchanged.
 * Endpoint leases, nft replacement authority, reset/profile/DMA ownership and
 * the eventual synchronized table commit remain separate common-core gates.
 */
static inline int
mtk_ppe_mdma_patch_staging_entry(enum mtk_ppe_mdma_tx_format format,
			       void *entry, size_t bytes,
			       int ntype, int channel, int dma_ring)
{
	struct mtk_ppe_mdma_tx_words words;
	u32 ib1, kind, type_mask;
	u8 *data = entry;
	unsigned int type_shift, ib2_offset, minfo_offset;
	int ret;

	if (!data || bytes != MTK_PPE_MDMA_ENTRY_BYTES)
		return -EINVAL;
	switch (format) {
	case MTK_PPE_MDMA_TX_V1_EXTENDED:
		type_shift = 25;
		type_mask = 7;
		break;
	case MTK_PPE_MDMA_TX_V2:
		type_shift = 23;
		type_mask = 31;
		break;
	default:
		return -EOPNOTSUPP;
	}
	ib1 = get_unaligned_le32(data);
	/* Reject bound/FIN snapshots: this helper cannot mutate an active entry. */
	if (((ib1 >> 28) & 3) >= 2)
		return -EBUSY;
	kind = (ib1 >> type_shift) & type_mask;
	switch (kind) {
	case 0: /* IPv4 NAPT */
		ib2_offset = 16;
		minfo_offset = 64;
		break;
	case 5: /* IPv6 five-tuple route */
		ib2_offset = 56;
		minfo_offset = 80;
		break;
	default:
		return -EOPNOTSUPP;
	}
	ret = mtk_ppe_mdma_tx_encode(format, get_unaligned_le32(data + ib2_offset),
				  ntype, channel, dma_ring, &words);
	if (ret)
		return ret;
	put_unaligned_le32(words.ib2, data + ib2_offset);
	put_unaligned_le16(words.minfo, data + minfo_offset);
	put_unaligned_le16(words.winfo, data + minfo_offset + 2);
	return 0;
}
#endif
