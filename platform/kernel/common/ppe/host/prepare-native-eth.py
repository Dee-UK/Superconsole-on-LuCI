#!/usr/bin/env python3
"""Wire the common native PPE host into exact, independently pinned MAC drivers."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
PPE = BASE.parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def replace_one(text, before, after):
    if text.count(before) != 1:
        raise ValueError('native Ethernet source anchor differs: ' + before[:60])
    return text.replace(before, after, 1)


def guarded(call):
    return '#if IS_ENABLED(CONFIG_MTK_PPE_NATIVE_ETH)\n\t' + call + '\n#endif\n'


def function_edit(text, name, edit):
    start = text.index(name)
    end = text.index('\n}\n', start) + 3
    return text[:start] + edit(text[start:end]) + text[end:]


def transform(name, raw, soc):
    text = raw.decode()
    if name.endswith('mtk_eth_soc.h'):
        return replace_one(text, 'struct mtk_eth {\n', 'struct mtk_eth {\n' +
                           guarded('struct mtk_ppe_native_eth *native_ppe;')).encode()
    if name.endswith('/Kconfig') and soc == 'mt6990':
        # Preserve the existing default for other cohorts while making WED an
        # actual selectable feature. The native trial explicitly selects n.
        return replace_one(text,
                           'config NET_MEDIATEK_SOC_WED\n\tdepends on ARCH_MEDIATEK || COMPILE_TEST\n\tdef_bool NET_MEDIATEK_SOC != n\n',
                           'config NET_MEDIATEK_SOC_WED\n\tbool "MediaTek WED Ethernet integration"\n\tdepends on ARCH_MEDIATEK || COMPILE_TEST\n\tdefault NET_MEDIATEK_SOC != n\n').encode()
    if not name.endswith('mtk_eth_soc.c'):
        raise ValueError('unknown native Ethernet target')
    old_tc = soc == 'mt6990'
    selectors = ('#define SC_NATIVE_SOC_ID MTK_PPE_NATIVE_' + soc.upper() + '\n' +
                 '#define SC_NATIVE_SOC_COMPAT "mediatek,' + soc + '-eth"\n' +
                 '#define SC_NATIVE_HAS_OLD_TC ' + str(int(old_tc)) + '\n' +
                 '#define SC_NATIVE_DMA_DOMAIN_VALID(eth) ' +
                 ('((eth)->dma_dev == (eth)->dev)' if old_tc else 'true') + '\n' +
                 '#define SC_NATIVE_HOST_ADMISSIBLE(eth) ' +
                 ('(!(eth)->soc->offload_version && !(eth)->soc->ppe_num && SC_NATIVE_DMA_DOMAIN_VALID(eth))'
                  if old_tc else '(!(eth)->soc->offload_version)') + '\n')
    # All private headers and register access declarations are visible here.
    text = replace_one(text, 'static int mtk_msg_level = -1;\n', selectors +
                       '#include "sc_native_ethernet.inc"\n\nstatic int mtk_msg_level = -1;\n')
    if old_tc:
        text = replace_one(text, '\t.ndo_setup_tc\t\t= mtk_eth_setup_tc,\n',
                           '#if IS_ENABLED(CONFIG_MTK_PPE_NATIVE_ETH)\n' +
                           '\t.ndo_setup_tc\t\t= sc_native_eth_setup_tc,\n#else\n' +
                           '\t.ndo_setup_tc\t\t= mtk_eth_setup_tc,\n#endif\n')
    else:
        text = replace_one(text, '//\t.ndo_setup_tc\t\t= mtk_eth_setup_tc,\n',
                           '#if IS_ENABLED(CONFIG_MTK_PPE_NATIVE_ETH)\n' +
                           '\t.ndo_setup_tc\t\t= sc_native_eth_setup_tc,\n#endif\n')
    text = function_edit(text, 'static void mtk_clk_disable(', lambda body:
                         replace_one(body, '\n\tfor (clk =', '\n' +
                                     guarded('sc_native_eth_pause(eth);') + '\n\tfor (clk ='))
    text = function_edit(text, 'int mtk_hw_init(', lambda body:
                         replace_one(body, '\n\tif (' + ('!reset && ' if old_tc else '') +
                                     'test_and_set_bit(MTK_HW_INIT,', '\n' +
                                     guarded('sc_native_eth_pause(eth);') + '\n\tif (' +
                                     ('!reset && ' if old_tc else '') + 'test_and_set_bit(MTK_HW_INIT,'))
    text = function_edit(text, 'int mtk_stop(', lambda body:
                         replace_one(body, '\n\tphylink_stop(mac->phylink);', '\n' +
                                     guarded('sc_native_eth_revoke(eth);') +
                                     '\n\tphylink_stop(mac->phylink);'))
    text = function_edit(text, 'int mtk_open(', lambda body:
                         replace_one(body, '\n\tphylink_start(mac->phylink);', '\n' +
                                     guarded('sc_native_eth_resume(eth);') +
                                     '\n\tphylink_start(mac->phylink);'))
    text = replace_one(text, '\t\terr = register_netdev(eth->netdev[i]);\n',
                       guarded('\tsc_native_eth_features(eth, eth->netdev[i]);') +
                       '\t\terr = register_netdev(eth->netdev[i]);\n')
    text = replace_one(text, '\tplatform_set_drvdata(pdev, eth);\n',
                       '\tplatform_set_drvdata(pdev, eth);\n' +
                       guarded('sc_native_eth_attach(eth, platform_get_resource(pdev, IORESOURCE_MEM, 0));'))
    text = function_edit(text, 'static void mtk_remove(', lambda body:
                         replace_one(body, '\n\t/* stop all devices', '\n' +
                                     guarded('sc_native_eth_shutdown(eth);') +
                                     '\n\t/* stop all devices'))
    text = function_edit(text, 'static int mtk_cleanup(', lambda body:
                         replace_one(body, '\n\treturn 0;\n', '\n' +
                                     guarded('sc_native_eth_detach(eth);') + '\n\treturn 0;\n'))
    text = function_edit(text, 'static void mtk_get_ethtool_stats(', lambda body:
                         replace_one(body, '\n\tif (unlikely(test_bit(MTK_RESETTING,', '\n' +
                                     guarded('mtk_ppe_native_eth_stats(mac->hw->native_ppe, data);\n\tdata += MTK_NATIVE_STAT_COUNT;') +
                                     '\n\tif (unlikely(test_bit(MTK_RESETTING,'))
    # Prepend to the existing statistics instead of changing page-pool offsets.
    # Keep declarations before statements in the MT6990 scoped switch case.
    text = function_edit(text, 'static void mtk_get_strings(', lambda body:
                         replace_one(body, '\n\t\tfor (i = 0;', '\n' +
                                     guarded('\tsc_native_eth_stat_strings(data);\n\t\tdata += MTK_NATIVE_STAT_COUNT * ETH_GSTRING_LEN;') +
                                     '\n\t\tfor (i = 0;'))
    if old_tc:
        text = function_edit(text, 'static int mtk_get_sset_count(', lambda body:
                             replace_one(body, '\n\t\tif (mtk_page_pool_enabled(', '\n' +
                                         guarded('\tcount += MTK_NATIVE_STAT_COUNT;') +
                                         '\n\t\tif (mtk_page_pool_enabled('))
    else:
        text = function_edit(text, 'static int mtk_get_sset_count(', lambda body:
                             replace_one(body, '\t\treturn ARRAY_SIZE(mtk_ethtool_stats);',
                                         '\t\treturn ARRAY_SIZE(mtk_ethtool_stats)\n' +
                                         '#if IS_ENABLED(CONFIG_MTK_PPE_NATIVE_ETH)\n' +
                                         '\t\t       + MTK_NATIVE_STAT_COUNT\n#endif\n\t\t       ;'))
    return text.encode()


def safe_path(tree, name):
    path = tree / name
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('native Ethernet symlink: ' + name)
    return path


def prepare(tree, soc):
    lock = json.loads((BASE / 'native-eth-source.lock.json').read_text())
    row = lock['native'][soc]
    for name, value in lock['owned'].items():
        if sha((PPE / name).read_bytes()) != value:
            raise ValueError('owned Ethernet source differs: ' + name)
    for name, value in lock['prepared-context'].items():
        if sha(safe_path(tree, name).read_bytes()) != value:
            raise ValueError('prepared Ethernet dependency differs: ' + name)
    matches = [variant for variant in row['variants']
               if all(sha(safe_path(tree, name).read_bytes()) == hashes['before']
                      for name, hashes in variant['files'].items())]
    if len(matches) != 1:
        raise ValueError('native Ethernet bundle differs or is ambiguous')
    variant = matches[0]
    outputs = {}
    for name, hashes in variant['files'].items():
        path = safe_path(tree, name)
        raw = transform(name, path.read_bytes(), soc)
        if sha(raw) != hashes['after']:
            raise ValueError('native Ethernet postimage differs: ' + name)
        outputs[path] = raw
    additions = {
        'include/linux/mtk_ppe_native_eth.h': 'host/mtk_ppe_native_eth.h',
        'drivers/net/mediatek-ppe/mtk_ppe_native_eth.c': 'host/mtk_ppe_native_eth.c',
        row['driver'] + '/sc_native_ethernet.inc': 'host/native-ethernet-adapter.inc',
    }
    for name, source in additions.items():
        path = safe_path(tree, name)
        if path.exists():
            raise ValueError('native Ethernet output exists: ' + name)
        outputs[path] = (PPE / source).read_bytes()
    for name, append in {
        'drivers/net/mediatek-ppe/Kconfig': (BASE / 'Kconfig.native-eth').read_bytes(),
        'drivers/net/mediatek-ppe/Makefile': b'\nobj-$(CONFIG_MTK_PPE_NATIVE_ETH) += mtk_ppe_native_hw.o mtk_ppe_flow_rule.o mtk_ppe_native_flow.o mtk_ppe_native_ft.o mtk_ppe_native_eth.o\n',
    }.items():
        path = safe_path(tree, name)
        outputs[path] = path.read_bytes() + append
    # Validate every dependency and output before mutating any source.
    for path, raw in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return {'version': 1, 'contract': lock['contract'], 'soc': soc,
            'source-variant': variant['id'], 'files': variant['files'],
            'outputs': {str(path.relative_to(tree)): sha(raw) for path, raw in outputs.items()},
            'owned': lock['owned'], 'prepared-context': lock['prepared-context'],
            'routing': 'Authenticated GDMA unicast selector only; exact software route restored',
            'native-ft-only': True, 'hardware-qualified': False,
            'full-kernel-link-qualified': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tree', type=Path, required=True)
    parser.add_argument('--soc', choices=('mt6890', 'mt6990'), required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    args = parser.parse_args()
    if args.receipt.exists():
        raise ValueError('native Ethernet receipt exists')
    args.receipt.write_text(json.dumps(prepare(args.tree, args.soc), indent=2) + '\n')
