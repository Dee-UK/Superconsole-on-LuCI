/* SPDX-License-Identifier: GPL-2.0-only */
/* Native DSA owns tags; preserve them in the mixed direct-PHY/switch datapath. */
#if IS_ENABLED(CONFIG_MT753X_GSW) && IS_ENABLED(CONFIG_NET_DSA_MT7530)
#error "MT753x swconfig and native DSA cannot own the same switch"
#endif
#if IS_ENABLED(CONFIG_MTK_ETHERNET_DSA) && (IS_ENABLED(CONFIG_HW_NAT) || IS_ENABLED(CONFIG_EDMA_RX))
#error "Native DSA software-tag baseline excludes unqualified HNAT/EDMA paths"
#endif

static int mtk_rx_mac_index(bool mt7628, bool software_dsa, u32 source, u32 flags)
{
	if (mt7628 || (!software_dsa && (flags & RX_DMA_SPECIAL_TAG)))
		return 0;
	return (int)((source >> RX_DMA_FPORT_SHIFT) & RX_DMA_FPORT_MASK) - 1;
}

static netdev_features_t mtk_dsa_software_features(netdev_features_t features)
{
	return features & ~(NETIF_F_CSUM_MASK | NETIF_F_RXCSUM | NETIF_F_GSO_MASK |
		NETIF_F_LRO | NETIF_F_HW_VLAN_CTAG_TX | NETIF_F_HW_VLAN_CTAG_RX);
}

static int mtk_dsa_pcs_generation(phy_interface_t interface)
{
	switch (interface) {
	case PHY_INTERFACE_MODE_2500BASEX:
		return 1; /* existing 3.125G SGMII analogue/GEN2 programming */
	case PHY_INTERFACE_MODE_1000BASEX:
	case PHY_INTERFACE_MODE_SGMII:
		return 0;
	default:
		return -EINVAL;
	}
}

static bool mtk_rx_checksum_valid(bool software_dsa, u32 descriptor, u32 valid)
{
	return !software_dsa && (descriptor & valid);
}

static u32 mtk_dsa_gdma_config(u32 flags, bool dsa_conduit)
{
	flags &= ~(MTK_GDMA_SPECIAL_TAG | MTK_GDMA_ICS_EN |
		MTK_GDMA_TCS_EN | MTK_GDMA_UCS_EN);
	/* GDMA parsing lets PPE locate the IP tuple behind an MTK switch tag.
	 * It is separate from CDM tag stripping: retain the in-band header for
	 * Linux tag_mtk on the CPU/software fallback path.
	 */
	if (dsa_conduit)
		flags |= MTK_GDMA_SPECIAL_TAG;
	return flags;
}
