#!/usr/bin/env python3
"""Resolve native DT/NVMEM identity before allocating/registering MT6890 MACs."""
import argparse
import hashlib
import json
from pathlib import Path

NAME = 'drivers/misc/mediatek/ethernet/mtk_eth_soc.c'
BEFORE = '49c75ae374886b9f860a8e6c1298845eb2fcaf686df6ae65de6cd360d938f09d'
RESOLVE = '''static int mtk_resolve_mac_identity(struct device_node *np, u8 *addr)
{
	int ret = of_get_mac_address(np, addr);

	if (!ret)
		return 0;
	/* A declared provider must never silently become a random identity. */
	if (of_property_present(np, "nvmem-cells") ||
	    of_property_present(np, "nvmem-cell-names") ||
	    of_property_present(np, "mac-address") ||
	    of_property_present(np, "local-mac-address") ||
	    of_property_present(np, "address"))
		return ret == -ENOENT ? -EINVAL : ret;
	/* Preserve probe deferral and read errors even for lookup-table providers. */
	return ret == -ENODEV ? -ENOENT : ret;
}

'''

def transform(raw):
    # Keep historical /chosen compatibility only for boards without a binding.
    start = raw.index(b'static void hex_dump(')
    end = raw.index(b'/*END add at cmd', start)
    raw = raw[:start] + b'''static const u8 *get_eth_mac_addr(const char *key)
{
	struct device_node *node = of_find_node_by_path("/chosen");
	const char *value;
	static u8 addr[ETH_ALEN];
	bool valid = false;

	if (!node)
		return NULL;
	if (!of_property_read_string(node, key, &value))
		valid = strlen(value) == 17 && mac_pton(value, addr) &&
			is_valid_ether_addr(addr);
	of_node_put(node);
	return valid ? addr : NULL;
}
''' + raw[end:]
    start = raw.index(b'static int mtk_init(')
    end = raw.index(b'static void mtk_uninit(', start)
    raw = raw[:start] + b'''static int mtk_init(struct net_device *dev)
{
	struct mtk_mac *mac = netdev_priv(dev);
	const u8 *addr;

	/* Native DT/NVMEM was resolved before allocation, without registration. */
	if (is_valid_ether_addr(dev->dev_addr))
		return 0;
	addr = get_eth_mac_addr(mac->id == 0 ? "mac1" : "mac0");
	if (addr)
		eth_hw_addr_set(dev, addr);
	else
		eth_hw_addr_random(dev);
	return 0;
}

''' + raw[end:]
    anchor = b'static int mtk_add_mac(struct mtk_eth *eth, struct device_node *np)'
    if raw.count(anchor) != 1: raise ValueError('MAC allocation anchor differs')
    raw = raw.replace(anchor, RESOLVE.encode() + anchor)
    anchor = b'\tint mac_type;\n'
    if raw.count(anchor) != 1: raise ValueError('MAC declaration differs')
    raw = raw.replace(anchor, anchor + b'\tu8 identity[ETH_ALEN];\n')
    anchor = b'\teth->netdev[id] = alloc_etherdev(sizeof(*mac));'
    if raw.count(anchor) != 1: raise ValueError('MAC allocation differs')
    raw = raw.replace(anchor, b'''\terr = mtk_resolve_mac_identity(np, identity);
	if (err && err != -ENOENT)
		return dev_err_probe(eth->dev, err, "MAC identity unavailable\\n");

''' + anchor)
    anchor = b'\tmac = netdev_priv(eth->netdev[id]);'
    if raw.count(anchor) != 1: raise ValueError('MAC private data differs')
    raw = raw.replace(anchor, b'\tif (!err)\n\t\teth_hw_addr_set(eth->netdev[id], identity);\n' + anchor)
    # A second MAC may defer after the first has allocated its phylink. Preserve
    # the errno and release that partial construction before a probe retry.
    start = raw.index(b'int build_mac_interface(')
    end = raw.index(b'/*End:combo', start)
    part = raw[start:end]
    part = part.replace(b'pr_err("%s %d mac_name is NULL",__func__,__LINE__);',
                        b'pr_err("%s %d mac_name is NULL",__func__,__LINE__);\n        err = -ENOMEM;')
    part = part.replace(b'pr_err("%s %d mac_np is NULL",__func__,__LINE__);',
                        b'pr_err("%s %d mac_np is NULL",__func__,__LINE__);\n            err = -ENODEV;')
    # Other functions in this range have their own error contracts. Change only
    # the first function's fail return, immediately before its closing brace.
    anchor = b'    return -1;\n}\n'
    if anchor not in part: raise ValueError('MAC builder failure return differs')
    part = part.replace(anchor, b'    return err;\n}\n', 1)
    raw = raw[:start] + part + raw[end:]
    for old, new in [
        (b'err = e5_add_stock_fixed_link_macs(eth, pdev->dev.of_node);\n\t\tif (err)\n\t\t\tgoto err_deinit_hw;',
         b'err = e5_add_stock_fixed_link_macs(eth, pdev->dev.of_node);\n\t\tif (err)\n\t\t\tgoto err_free_dev;'),
        (b'dev_err(eth->dev,"build_mac_interface err=%d",err);\n\t\tgoto err_deinit_hw;',
         b'dev_err(eth->dev,"build_mac_interface err=%d",err);\n\t\tgoto err_free_dev;'),
        (b'free_netdev:\n\tfree_netdev(eth->netdev[id]);\n\treturn err;',
         b'free_netdev:\n\tfree_netdev(eth->netdev[id]);\n\teth->netdev[id] = NULL;\n\teth->mac[id] = NULL;\n\treturn err;')]:
        if raw.count(old) != 1: raise ValueError('MAC unwind anchor differs')
        raw = raw.replace(old, new)
    start = raw.index(b'static int mtk_free_dev(')
    end = raw.index(b'static int mtk_unreg_dev(', start)
    raw = raw[:start] + b'''static int mtk_free_dev(struct mtk_eth *eth)
{
	int i;

	for (i = 0; i < MTK_MAC_COUNT; i++) {
		if (!eth->netdev[i])
			continue;
		if (eth->mac[i] && eth->mac[i]->phylink)
			phylink_destroy(eth->mac[i]->phylink);
		free_netdev(eth->netdev[i]);
		eth->netdev[i] = NULL;
		eth->mac[i] = NULL;
	}
	return 0;
}

''' + raw[end:]
    # The two construction-error branches now also release MAC allocations.
    # Preserve the line count while removing their unreferenced former label.
    old = b'err_deinit_hw:\n\tmtk_hw_deinit(eth);'
    if raw.count(old) != 1 or b'goto err_deinit_hw;' in raw: raise ValueError('hardware cleanup label still referenced')
    raw = raw.replace(old, b'\n\tmtk_hw_deinit(eth);')
    return raw

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'receipt'): p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args(); path = a.tree / NAME
    if a.receipt.exists() or any(x.is_symlink() for x in [path, *path.parents]): raise ValueError('unsafe destination')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != BEFORE: raise ValueError('Ethernet preimage differs')
    new = transform(raw); path.write_bytes(new)
    a.receipt.write_text(json.dumps({'path': NAME, 'before': BEFORE, 'after': hashlib.sha256(new).hexdigest(),
        'scope': 'native per-MAC DT/NVMEM resolved before allocation; provider errors/defer preserved; no identity logging or individual values; legacy unbound compatibility retained'}, indent=2) + '\n')
