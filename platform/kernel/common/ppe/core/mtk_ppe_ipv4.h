/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _SC_MTK_PPE_IPV4_H
#define _SC_MTK_PPE_IPV4_H

#include <linux/etherdevice.h>
#include <linux/string.h>
#include <linux/unaligned.h>
#include <linux/mtk_ppe_mdma_entry.h>
#include "mtk_ppe_profile.h"

/* Scalars are host values, converted once by the native flow-rule parser.
 * Only IPv4 TCP NAPT is represented. The backend owns the eventual state-last
 * DMA publication; this helper writes ordinary scratch memory only.
 */
struct mtk_ppe_ipv4_tuple {
	u32 src, dst;
	u16 sport, dport;
};

struct mtk_ppe_ipv4_rule {
	struct mtk_ppe_ipv4_tuple original, translated;
	u8 source_mac[ETH_ALEN], dest_mac[ETH_ALEN];
	u8 ingress_port, egress_port, dscp;
	u8 dsa_port_mask; /* zero: direct MAC; otherwise one MTK-tag user port */
	int channel; /* only for cellular egress, never inferred from a name */
	int vlan; /* -1: untagged; otherwise one 802.1Q TCI */
};

static inline bool mtk_ppe_profile_valid(const struct mtk_ppe_profile *p)
{
	return p && p->entries == MTK_PPE_NATIVE_ENTRIES &&
		p->entry_bytes == MTK_PPE_NATIVE_ENTRY_BYTES && p->mib_bytes == 16 &&
		!p->entry_80b && p->reset_reg == 0x34 && p->reset_mask == (1U << 31) &&
		p->default_cpu_port1 == 0x0e7bb777 &&
		((p->format == MTK_PPE_MDMA_TX_V1_EXTENDED && p->timestamp_bits == 14 &&
		  p->ppe_offset[0] == 0xc00 && p->ppe_offset[1] == 0x1000 &&
		  p->mdma_offset == 0x4000 && !p->table_config_extra &&
		  p->vlan_shift == 16 && p->vlan_tag_bit == 20 && p->cache_bit == 22 &&
		  p->ttl_bit == 24 && p->mib_bit == 10 && !p->source_port_shift && p->mib_counter_bits == 48) ||
		 (p->format == MTK_PPE_MDMA_TX_V2 && p->timestamp_bits == 8 &&
		  p->ppe_offset[0] == 0x2000 && p->ppe_offset[1] == 0x2400 &&
		  p->mdma_offset == 0x5400 && p->table_config_extra == ((1U << 20) | (1U << 24)) &&
		  p->vlan_shift == 14 && p->vlan_tag_bit == 18 && p->cache_bit == 20 &&
		  p->ttl_bit == 22 && p->mib_bit == 15 && p->source_port_shift == 8 && p->mib_counter_bits == 64));
}

static inline u16 mtk_ppe_ipv4_hash(const struct mtk_ppe_ipv4_tuple *t)
{
	u32 ports = ((u32)t->sport << 16) | t->dport;
	u32 hash = (ports & t->dst) | (~ports & t->src);

	hash = (hash >> 24) | (hash << 8);
	hash ^= ports ^ t->dst ^ t->src;
	hash ^= hash >> 16;
	return (hash << 2) & (MTK_PPE_NATIVE_ENTRIES - 1);
}

static inline int mtk_ppe_ipv4_prepare(const struct mtk_ppe_profile *p,
				    const struct mtk_ppe_ipv4_rule *r,
				    void *output, size_t size)
{
	u8 entry[MTK_PPE_NATIVE_ENTRY_BYTES] = {};
	u32 ib1, ib2;
	bool cellular_out;
	int ret;

	if (!output || size != sizeof(entry) || !r || !mtk_ppe_profile_valid(p))
		return -EINVAL;
	cellular_out = r->egress_port == 10;
	/* One routed Ethernet/cellular pair only; no bridging or radio offload. */
	if (cellular_out ? (r->ingress_port != 1 && r->ingress_port != 2) :
	    (r->ingress_port != 10 || (r->egress_port != 1 && r->egress_port != 2)))
		return -EOPNOTSUPP;
	/* A single switch user port is authenticated by the host. VLAN stacking
	 * and multi-user sharing of a tuple-only FOE table are outside this scope. */
	if (r->dsa_port_mask && ((r->dsa_port_mask & (r->dsa_port_mask - 1)) ||
	    r->dsa_port_mask > 0x80 || r->vlan >= 0))
		return -EOPNOTSUPP;
	if (r->vlan < -1 || r->vlan > 0xffff || (r->vlan >= 0 && cellular_out))
		return -EOPNOTSUPP;
	if (!cellular_out && (!is_valid_ether_addr(r->source_mac) || !is_valid_ether_addr(r->dest_mac)))
		return -EINVAL;
	if (!cellular_out && r->channel != -1)
		return -EINVAL;
	ib1 = (1U << 28) | (1U << p->ttl_bit) | (1U << p->cache_bit);
	if (p->source_port_shift)
		ib1 |= (u32)r->ingress_port << p->source_port_shift;
	if (r->vlan >= 0)
		ib1 |= (1U << p->vlan_shift) | (1U << p->vlan_tag_bit);
	ib2 = ((u32)r->dscp << 24) | (1U << p->mib_bit);
	if (!cellular_out) {
		if (p->format == MTK_PPE_MDMA_TX_V1_EXTENDED)
			ib2 |= ((u32)r->egress_port << 5) | (1U << 17) | ((u32)r->egress_port << 18);
		else
			ib2 |= ((u32)r->egress_port << 9) | (1U << 19) | ((u32)r->egress_port << 20);
	}
	if (r->dsa_port_mask && !cellular_out)
		ib1 |= 1U << p->vlan_shift; /* native MTK special tag, VPM stays zero */
	put_unaligned_le32(ib1, entry);
	put_unaligned_le32(r->original.src, entry + 4);
	put_unaligned_le32(r->original.dst, entry + 8);
	put_unaligned_le16(r->original.dport, entry + 12);
	put_unaligned_le16(r->original.sport, entry + 14);
	put_unaligned_le32(ib2, entry + 16);
	put_unaligned_le32(r->translated.src, entry + 20);
	put_unaligned_le32(r->translated.dst, entry + 24);
	put_unaligned_le16(r->translated.dport, entry + 28);
	put_unaligned_le16(r->translated.sport, entry + 30);
	put_unaligned_le16(r->vlan < 0 ? 0 : r->vlan, entry + 44);
	put_unaligned_le16(r->dsa_port_mask && !cellular_out ?
			     r->dsa_port_mask : ETH_P_IP, entry + 46);
	put_unaligned_le32(get_unaligned_be32(r->dest_mac), entry + 48);
	put_unaligned_le16(get_unaligned_be16(r->dest_mac + 4), entry + 54);
	put_unaligned_le32(get_unaligned_be32(r->source_mac), entry + 56);
	put_unaligned_le16(get_unaligned_be16(r->source_mac + 4), entry + 62);
	if (cellular_out) {
		ret = mtk_ppe_mdma_patch_staging_entry(p->format, entry, sizeof(entry), 0, r->channel, 0);
		if (ret)
			return ret;
	}
	memcpy(output, entry, sizeof(entry));
	return 0;
}

static inline u32 mtk_ppe_ipv4_bind_word(const struct mtk_ppe_profile *p,
				      const void *entry, u32 timestamp)
{
	u32 mask = (1U << p->timestamp_bits) - 1;
	u32 ib1 = get_unaligned_le32(entry);

	return (ib1 & ~((3U << 28) | mask)) | (2U << 28) | (timestamp & mask);
}

/* MIB serial reads are clear-on-read deltas, never direct live DMA snapshots.
 * The backend serializes reads and accumulates them exactly once per flow.
 */
static inline void mtk_ppe_mib_decode(const struct mtk_ppe_profile *p,
				    const u32 words[4], u64 *bytes, u64 *packets)
{
	if (p->mib_counter_bits == 48) {
		*bytes = ((u64)(words[1] & 0xffff) << 32) | words[0];
		*packets = ((u64)(words[2] & 0xffffff) << 16) | (words[1] >> 16);
	} else {
		*bytes = ((u64)words[1] << 32) | words[0];
		*packets = ((u64)words[3] << 32) | words[2];
	}
}

#endif
