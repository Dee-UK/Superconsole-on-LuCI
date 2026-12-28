#!/usr/bin/env python3
"""Add native DSA to the pinned MAC without changing its legacy configuration."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
MAC = 'drivers/misc/mediatek/ethernet/mtk_eth_soc.c'
KCONFIG = 'drivers/misc/mediatek/ethernet/Kconfig'
SWITCH = 'drivers/net/phy/mtk/mt753x/Kconfig'
HELPER = 'drivers/misc/mediatek/ethernet/mtk-dsa-datapath.inc'
TAG = 'net/dsa/tag_mtk.c'
FLOW = 'net/netfilter/nf_flow_table_core.c'
NATIVE = 'drivers/net/dsa/mt7530.c'
BINDING = 'Documentation/devicetree/bindings/net/dsa/mediatek,mt7530.yaml'


def sha(raw): return hashlib.sha256(raw).hexdigest()


def once(s, old, new):
    if s.count(old) != 1: raise ValueError('DSA context differs: ' + old[:70])
    return s.replace(old, new, 1)


def transform(data):
    s = data[MAC].decode()
    # The vendor registers MAC1 first, so automatic eth%d names invert the DT
    # IDs. Native DSA consumers declare MAC0/direct eth0 and MAC1/conduit eth1.
    # Preserve the vendor ordering when this source is built without DSA.
    s = once(s, '\tfor (i = (MTK_MAX_DEVS-1); i >= 0; i--) {', '''\tfor (i = IS_ENABLED(CONFIG_MTK_ETHERNET_DSA) ? 0 : MTK_MAX_DEVS - 1;
\t     i >= 0 && i < MTK_MAX_DEVS;
\t     i += IS_ENABLED(CONFIG_MTK_ETHERNET_DSA) ? 1 : -1) {''')
    s = once(s, '#include "mtk_hwlro_dbg.h"', '#include "mtk_hwlro_dbg.h"\n#include "mtk-dsa-datapath.inc"')
    start = s.index('\t\t/* find out which mac the packet come from. values start at 1 */', s.index('int mtk_poll_rx('))
    end = s.index('\n#if defined(CONFIG_HW_NAT)', start)
    s = s[:start] + '''		/* A mixed direct-PHY/DSA board may use either MAC as conduit.
		 * Software tagging retains the header; FPORT still identifies MAC.
		 */
		mac = mtk_rx_mac_index(MTK_HAS_CAPS(eth->soc->caps, MTK_SOC_MT7628),
			IS_ENABLED(CONFIG_MTK_ETHERNET_DSA),
#if defined(CONFIG_MTK_ADMAV2)
			trxd.rxd5,
#else
			trxd.rxd4,
#endif
			trxd.rxd4);
''' + s[end:]
    start = s.index('\t\tif (!i && eth->netdev[0] && netdev_uses_dsa(eth->netdev[0]))')
    end = s.index('\n\t\tmtk_w32(eth, val, MTK_GDMA_FWD_CFG(i));', start)
    legacy = s[start:end]
    s = s[:start] + '''		if (IS_ENABLED(CONFIG_MTK_ETHERNET_DSA)) {
			val = mtk_dsa_gdma_config(val,
				eth->netdev[i] && netdev_uses_dsa(eth->netdev[i]));
			pr_info("%s mac %d special-tag parser %s\\n", __func__, i,
				(val & MTK_GDMA_SPECIAL_TAG) ? "enabled" : "disabled");
		} else {
''' + legacy + '\n\t\t}' + s[end:]
    old = '''		if ((!MTK_HAS_CAPS(eth->soc->caps, MTK_ADMAV2) &&
			(trxd.rxd4 & eth->rx_dma_l4_valid)) ||
			(MTK_HAS_CAPS(eth->soc->caps, MTK_ADMAV2) &&
			(trxd.rxd3 & eth->rx_dma_l4_valid)))'''
    new = '''		if (mtk_rx_checksum_valid(IS_ENABLED(CONFIG_MTK_ETHERNET_DSA),
			MTK_HAS_CAPS(eth->soc->caps, MTK_ADMAV2) ? trxd.rxd3 : trxd.rxd4,
			eth->rx_dma_l4_valid))'''
    s = once(s, old, new)
    s = once(s, '\tif (netdev_uses_dsa(dev)) {', '''	if (IS_ENABLED(CONFIG_MTK_ETHERNET_DSA)) {
		/* No hardware stripping or reinterpretation of native DSA tags. */
		mtk_m32(eth, MTK_CDMQ_STAG_EN, 0, MTK_CDMQ_IG_CTRL);
		mtk_m32(eth, MTK_CDMP_STAG_EN, 0, MTK_CDMP_IG_CTRL);
	} else if (netdev_uses_dsa(dev)) {''')
    anchor = '\teth->netdev[id]->features |= eth->soc->hw_features;'
    s = once(s, anchor, anchor + '''
	if (IS_ENABLED(CONFIG_MTK_ETHERNET_DSA)) {
		/* Establish correctness with Linux tag_mtk, checksum/segmentation
		 * and VLAN handling. Acceleration needs independent qualification.
		 */
		eth->netdev[id]->hw_features = mtk_dsa_software_features(eth->netdev[id]->hw_features);
		eth->netdev[id]->features = mtk_dsa_software_features(eth->netdev[id]->features);
		eth->netdev[id]->vlan_features = mtk_dsa_software_features(eth->netdev[id]->vlan_features);
	}''')
    anchor = '\teth->hwlro = MTK_HAS_CAPS(eth->soc->caps, MTK_HWLRO);'
    if s.count(anchor) != 2: raise ValueError('LRO initialization differs')
    s = s.replace(anchor, '\teth->hwlro = !IS_ENABLED(CONFIG_MTK_ETHERNET_DSA) &&\n\t\tMTK_HAS_CAPS(eth->soc->caps, MTK_HWLRO);')
    start = s.index('\t/*BEGIN auto detect and build device info', s.index('static int mtk_probe('))
    end = s.index('\n\t/*end: add oem phy adappt', start)
    old = s[start:end]
    s = s[:start] + '''	if (IS_ENABLED(CONFIG_MTK_ETHERNET_DSA)) {
		/* DT names each MAC, PHY and switch. Their native drivers own reset
		 * and MDIO; legacy scanning must not rewrite this topology.
		 */
		err = mtk_add_native_dt_macs(eth, pdev->dev.of_node);
		if (err)
			goto err_free_dev;
	} else {
''' + old + '\n\t}' + s[end:]
    helper = '''static int mtk_add_native_dt_macs(struct mtk_eth *eth,
				  struct device_node *parent)
{
	struct device_node *np;
	int err, gen, count = 0;
	phy_interface_t mode;
	u32 id;

	for_each_available_child_of_node(parent, np) {
		if (!of_device_is_compatible(np, "mediatek,eth-mac"))
			continue;
		/* Derive the retained PCS selectors from standard DT link mode,
		 * not from a scan's mutable board/PHY identity table.
		 */
		err = of_property_read_u32(np, "reg", &id);
		if (!err && id >= MTK_MAC_COUNT)
			err = -EINVAL;
		if (!err)
			err = of_get_phy_mode(np, &mode);
		if (!err) {
			gen = mtk_dsa_pcs_generation(mode);
			if (gen < 0)
				err = gen;
		}
		if (!err) {
			__mac_phy_mapping[id].mac_gen = gen;
			__mac_phy_mapping[id].sgmii_mode = 0;
			__mac_phy_mapping[id].pwr_type = 1;
			__mac_phy_mapping[id].phy_mode = SGMII;
			err = mtk_add_mac(eth, np);
		}
		if (err) {
			of_node_put(np);
			return err;
		}
		count++;
	}
	return count ? 0 : -ENODEV;
}

'''
    s = once(s, 'static int mtk_probe(struct platform_device *pdev)', helper + 'static int mtk_probe(struct platform_device *pdev)')
    k = data[KCONFIG].decode()
    k += '''
config MTK_ETHERNET_DSA
	bool "Native DSA software-tag datapath"
	depends on MTK_ETHERNET_SOC && NET_DSA
	default n
	help
	  Use explicit MAC/PHY/switch device-tree bindings and native DSA tags.
	  The initial mixed-MAC path uses software checksum, segmentation and
	  VLAN handling. Legacy HNAT and EDMA are excluded until qualified.
'''
    g = once(data[SWITCH].decode(), '\tdepends on PHYLIB', '\tdepends on PHYLIB\n\tdepends on NET_DSA_MT7530 = n')
    native = data[NATIVE].decode()
    reset_helper = '''static int mt7530_external_reset(struct mt7530_priv *priv)
{
	u32 assert_us = 5000, deassert_us = 0;
	struct device_node *np = priv->dev->of_node;
	int ret;

	if (of_find_property(np, "reset-assert-us", NULL)) {
		ret = of_property_read_u32(np, "reset-assert-us", &assert_us);
		if (ret)
			return ret;
	}
	if (of_find_property(np, "reset-deassert-us", NULL)) {
		ret = of_property_read_u32(np, "reset-deassert-us", &deassert_us);
		if (ret)
			return ret;
	}
	/* Validate the entire board timing contract before operating reset. */
	if (!assert_us || assert_us > 1000000 || deassert_us > 1000000)
		return -EINVAL;
	/* Retain the existing MT7530/MT7531 logical low/high GPIO API. */
	gpiod_set_value_cansleep(priv->reset, 0);
	usleep_range(assert_us, assert_us + 100);
	gpiod_set_value_cansleep(priv->reset, 1);
	if (deassert_us)
		usleep_range(deassert_us, deassert_us + 100);
	return 0;
}

'''
    native = once(native, 'static int\nmt7530_setup(struct dsa_switch *ds)', reset_helper + 'static int\nmt7530_setup(struct dsa_switch *ds)')
    old = '\t\tgpiod_set_value_cansleep(priv->reset, 0);\n\t\tusleep_range(5000, 5100);\n\t\tgpiod_set_value_cansleep(priv->reset, 1);'
    if native.count(old) != 2: raise ValueError('native external reset sites differ')
    native = native.replace(old, '\t\tret = mt7530_external_reset(priv);\n\t\tif (ret)\n\t\t\treturn ret;')
    binding = once(data[BINDING].decode(), '\n  reset-names:', '''
  reset-assert-us:
    $ref: /schemas/types.yaml#/definitions/uint32
    minimum: 1
    maximum: 1000000
    description: Minimum external reset low pulse; default is 5000 microseconds.

  reset-deassert-us:
    $ref: /schemas/types.yaml#/definitions/uint32
    minimum: 0
    maximum: 1000000
    description: Minimum settle delay after external reset goes high; default is zero.

  reset-names:''')
    tag = once(data[TAG].decode(), '\teth_skb_pad(skb);', '\tif (eth_skb_pad(skb))\n\t\treturn NULL;')
    anchor = 'static bool nf_flow_custom_gc('
    flow = once(data[FLOW].decode(), anchor,
                (BASE/'drivers/bridge-egress.inc').read_text() + '\n' + anchor)
    flow = once(flow, '\t    nf_flow_custom_gc(flow_table, flow))',
                '\t    nf_flow_custom_gc(flow_table, flow) ||\n'
                '\t    (IS_ENABLED(CONFIG_MTK_ETHERNET_DSA) &&\n'
                '\t     !test_bit(NF_FLOW_TEARDOWN, &flow->flags) &&\n'
                '\t     nf_flow_bridge_moved(flow)))')
    return {FLOW:flow.encode(), MAC:s.encode(), KCONFIG:k.encode(), SWITCH:g.encode(), TAG:tag.encode(), NATIVE:native.encode(), BINDING:binding.encode(),
        HELPER:(BASE/'drivers/mtk-dsa-datapath.inc').read_bytes()}


def reconcile(tree):
    # Exact adapted inputs and all outputs are validated before the first write.
    expected = json.loads((BASE/'dsa-source.lock.json').read_text())
    data = {}
    for name, digest in expected['inputs'].items():
        p = tree/name
        if any(q.is_symlink() for q in (p,*p.parents)): raise ValueError('symlink input')
        raw = p.read_bytes()
        if sha(raw) != digest: raise ValueError('DSA preimage differs: ' + name)
        data[name] = raw
    if (tree/HELPER).exists(): raise ValueError('DSA helper already present')
    result = transform(data)
    if {n:sha(v) for n,v in result.items()} != expected['outputs']: raise ValueError('DSA output identities differ')
    for name, raw in result.items(): (tree/name).write_bytes(raw)
    return [{'path':n,'before':sha(data[n]) if n in data else None,'after':sha(v)} for n,v in result.items()]


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('tree','receipt'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    if a.receipt.exists():raise ValueError('receipt exists')
    changes=reconcile(a.tree)
    a.receipt.write_text(json.dumps({'stage':'B-KRN-08 native DSA','recipe-sha256':sha(Path(__file__).read_bytes()),'changes':changes,'hardware-qualified':False,'legacy-policy':'inactive under original swconfig config; no accepted cohort changed'},indent=2)+'\n')
