#!/usr/bin/env python3
"""Use native declared MAC/PHY topology without mutable vendor discovery.

This opt-in source stage is common to direct-PHY and fixed-link MT6890 boards.
It does not alter an accepted source tree, DT, addresses or link policy.
"""
import argparse
import hashlib
import json
from pathlib import Path

NAME = 'drivers/misc/mediatek/ethernet/mtk_eth_soc.c'
BEFORE = 'bbba7f01715c4542ab50cd9200e24e1038bc51a77812df237d03e136effc85d6'
NATIVE = '''static int mtk_validate_dt_macs(struct device_node *parent)
{
	struct device_node *np, *phy;
	u32 id, address, mask = 0;
	int err;

	/* Validate all declarations before allocating the first netdev. */
	for_each_available_child_of_node(parent, np) {
		if (!of_device_is_compatible(np, "mediatek,eth-mac"))
			continue;
		err = of_property_read_u32(np, "reg", &id);
		if (err || id >= MTK_MAC_COUNT || (mask & BIT(id))) {
			of_node_put(np);
			return -EINVAL;
		}
		mask |= BIT(id);
		if (of_phy_is_fixed_link(np))
			continue;
		phy = of_parse_phandle(np, "phy-handle", 0);
		if (!phy) {
			of_node_put(np);
			return -ENODEV;
		}
		/* Native phylib owns C22/C45 IDs, discovery and PHY startup. */
		err = of_property_read_u32(phy, "reg", &address);
		if (!of_device_is_available(phy) || err || address >= PHY_MAX_ADDR)
			err = -EINVAL;
		of_node_put(phy);
		if (err) {
			of_node_put(np);
			return err;
		}
	}
	return mask == GENMASK(MTK_MAC_COUNT - 1, 0) ? 0 : -ENODEV;
}

static int mtk_add_dt_macs(struct mtk_eth *eth, struct device_node *parent)
{
	struct device_node *np;
	u32 id, i;
	int err;

	err = mtk_validate_dt_macs(parent);
	if (err)
		return dev_err_probe(eth->dev, err, "Invalid declared MAC topology\\n");
	/* Preserve established MAC creation/registration ordering. */
	for (i = 0; i < MTK_MAC_COUNT; i++) {
		for_each_available_child_of_node(parent, np) {
			if (of_device_is_compatible(np, "mediatek,eth-mac") &&
			    !of_property_read_u32(np, "reg", &id) && id == i)
				break;
		}
		if (!np)
			return -ENODEV;
		err = mtk_add_mac(eth, np);
		of_node_put(np);
		if (err)
			return err;
	}
	return 0;
}

'''

def transform(raw):
    start = raw.index(b'static int e5_add_stock_fixed_link_macs(')
    end = raw.index(b'static int mtk_probe(', start)
    raw = raw[:start] + NATIVE.encode() + raw[end:]
    start = raw.index(b'\terr = auto_detect_device(eth);', raw.index(b'static int mtk_probe('))
    end = raw.index(b'\n\tif (of_device_is_compatible(', start)
    discovery = raw[start:end]
    raw = raw[:start] + raw[end:]
    old = b'\t\t/* E5 stock DT already describes both MACs as fixed links. */\n\t\terr = e5_add_stock_fixed_link_macs(eth, pdev->dev.of_node);'
    if raw.count(old) != 1:
        raise ValueError('native MAC selection context differs')
    raw = raw.replace(old, b'\t\t/* Native DT owns fixed-link and direct-PHY topology. */\n\t\terr = mtk_add_dt_macs(eth, pdev->dev.of_node);')
    anchor = b'\t} else {\n\terr = build_device_info(pdev->dev.of_node,eth);'
    if raw.count(anchor) != 1:
        raise ValueError('legacy topology branch differs')
    raw = raw.replace(anchor, b'\t} else {\n' + discovery + b'\n\terr = build_device_info(pdev->dev.of_node,eth);')
    # A successful fixed-link speed lookup must also release its OF reference.
    old = b'\t\t\t\tmac->max_speed = 1000;\n\t\t\t}\n\t\t} else {'
    new = b'\t\t\t\tmac->max_speed = 1000;\n\t\t\t} else {\n\t\t\t\tof_node_put(fixed_link_node);\n\t\t\t}\n\t\t} else {'
    if raw.count(old) != 1:
        raise ValueError('fixed-link reference context differs')
    return raw.replace(old, new)

def prepare(tree, receipt):
    path = tree / NAME
    if receipt.exists() or any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('unsafe native topology destination')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != BEFORE:
        raise ValueError('native topology source preimage differs')
    output = transform(raw)
    path.write_bytes(output)
    receipt.write_text(json.dumps({
        'version': 1, 'path': NAME, 'before': BEFORE,
        'after': hashlib.sha256(output).hexdigest(),
        'scope': 'Native fixed-link/direct-PHY topology; validate all MACs before allocation; preserve ordering and native identity resolution',
        'vendor-dynamic-topology-skipped': 'MT6890 native DT branch only',
        'phy-address-or-board-name-in-new-driver': False,
        'hardware-qualified': False, 'deployment-authorised': False,
    }, indent=2) + '\n')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tree', type=Path, required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    args = parser.parse_args()
    prepare(args.tree, args.receipt)
