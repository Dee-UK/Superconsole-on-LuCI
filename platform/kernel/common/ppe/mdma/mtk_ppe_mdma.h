/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SC_MTK_PPE_MDMA_H
#define _SC_MTK_PPE_MDMA_H

#include <linux/errno.h>
#include <linux/types.h>
#include <linux/unaligned.h>

/* The MED descriptors reviewed for both SoCs contain eight little-endian words.
 * INFO5 is word index 4, not INFO4 (which holds VLAN information).
 */
#define MTK_PPE_MDMA_SNAPSHOT_SIZE 32
#define MTK_PPE_MDMA_ENTRIES 16384

struct mtk_ppe_mdma_hint {
	u16 entry;
	u8 reason;
	u8 source_port;
};

/* Decode only a caller-owned snapshot. No ring access, DMA ownership change,
 * skb mutation or flow binding occurs here. A hint never authorizes a bind.
 * The common initial table policy is 16K; wider unqualified tables fail closed.
 */
static inline int
mtk_ppe_mdma_decode(const void *snapshot, size_t length, u32 entries,
		    struct mtk_ppe_mdma_hint *hint)
{
	u32 info5;
	u16 entry;

	if (!hint)
		return -EINVAL;
	*hint = (struct mtk_ppe_mdma_hint) {};
	if (!snapshot || length != MTK_PPE_MDMA_SNAPSHOT_SIZE ||
	    entries != MTK_PPE_MDMA_ENTRIES)
		return -EINVAL;

	info5 = get_unaligned_le32((const u8 *)snapshot + 16);
	entry = info5 & 0x7fff;
	if (entry >= entries)
		return -ERANGE;

	hint->entry = entry;
	hint->reason = (info5 >> 18) & 0x1f;
	hint->source_port = (info5 >> 26) & 0xf;
	return 0;
}

#endif
