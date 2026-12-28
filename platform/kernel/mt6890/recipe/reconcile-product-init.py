#!/usr/bin/env python3
"""Remove inherited trial defaults after the pinned K3 power transformation."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
LPM = 'drivers/misc/mediatek/lpm/modules/debug/'


def replace(text, before, after):
    if text.count(before) != 1:
        raise ValueError('product-init anchor differs: ' + before[:80])
    return text.replace(before, after, 1)


def transform(data):
    out = {p: raw.decode() for p, raw in data.items()}
    p = LPM + 'mt6890/mt6890_dbg_init.c'
    s = out[p]
    start = s.index('static int __init mt6890_dbg_early_initcall(void)')
    end = s.index('module_init(mt6890_dbg_init);', start)
    out[p] = s[:start] + (BASE/'recipe/product-lpm-init.inc').read_text() + '\n' + s[end:]
    out[p] = replace(out[p], '#include <linux/fs.h>', '#include <linux/fs.h>\n#include <linux/bitops.h>')
    # These paired cleanups are also needed on module initialization failure.
    for p, name in [
        (LPM+'mt6890/mt6890_dbg_fs.c', 'mt6890_dbg_fs_exit'),
        (LPM+'mt6890/mt6890_dbg_power_gs.c', 'mt6890_power_gs_deinit'),
        (LPM+'mt6890/mt6890_lpm_trace_event.c', 'mt6890_lpm_trace_deinit'),
        (LPM+'v1/lpm_dbg_fs_common.c', 'lpm_dbg_common_fs_exit'),
        (LPM+'v1/mtk_cpupm_dbg.c', 'mtk_cpupm_dbg_exit'),
        (LPM+'v1/lpm_dbg_logger.c', 'lpm_logger_deinit'),
        (LPM+'v1/lpm_dbg_cpuidle_status.c', 'mtk_cpuidle_status_exit'),
        (LPM+'cpc_v3/mtk_cpuidle_cpc.c', 'mtk_cpc_exit'),
        (LPM+'cpc_v3/mtk_cpuidle_cpc.h', 'mtk_cpc_exit'),
    ]:
        out[p] = replace(out[p], 'void __exit '+name, 'void '+name)
    p = 'drivers/misc/mediatek/lpm/Kconfig'
    out[p] += (BASE/'recipe/product-diagnostics.kconfig').read_text()
    p = 'drivers/regulator/core.c'
    out[p] = replace(out[p], '/* E5 first PMIF trial: preserve rails until all consumers are ported. */\nstatic bool regulator_ignore_unused = true;',
                     '/* Explicit regulator_ignore_unused boot option remains available for diagnostics. */\nstatic bool regulator_ignore_unused;')
    p = 'drivers/clk/mediatek/clk-mt6890.c'
    for name in ['TMR', 'AP']:
        start = out[p].index('\t/* Temporary E5 PMIF ownership diagnostic; missing bus driver. */')
        end = out[p].index('\n\t},', start) + len('\n\t},')
        block = out[p][start:end]
        if 'CLK_IFRAO_PMIC_'+name+'_SET' not in block:
            raise ValueError('PMIF gate order differs')
        block = replace(block, '\t\t.flags = CLK_IS_CRITICAL,\n', '')
        block = replace(block, '\t/* Temporary E5 PMIF ownership diagnostic; missing bus driver. */',
                        '\t/* Native PMIF consumer owns this clock. */')
        out[p] = out[p][:start] + block + out[p][end:]
    # Preserve diagnostic code and existing bench safety checks, but exclude
    # register observations entirely from the ordinary product path.
    for p, anchor in [
        ('drivers/soc/mediatek/mtk-dvfsrc.c', ' static atomic_t requests = ATOMIC_INIT(0);'),
        ('drivers/soc/mediatek/mtk-dvfsrc-start.c', ' static DEFINE_MUTEX(owner);'),
        ('drivers/misc/mediatek/ethernet/e5-ethernet-observe.inc', '\tstatic atomic_t budget[2] = { ATOMIC_INIT(0), ATOMIC_INIT(0) };'),
    ]:
        # Place the guard after declarations, before the first operation.
        if anchor not in out[p]:
            raise ValueError('observation anchor differs: '+p)
        first = {'drivers/soc/mediatek/mtk-dvfsrc.c':' if (!dev ||',
                 'drivers/soc/mediatek/mtk-dvfsrc-start.c':' if (phase >=',
                 'drivers/misc/mediatek/ethernet/e5-ethernet-observe.inc':'\tif (mac->id <'}[p]
        pos = out[p].index(first, out[p].index(anchor))
        out[p] = out[p][:pos] + '\tif (!IS_ENABLED(CONFIG_MTK_BSP_DIAGNOSTICS))\n\t\treturn;\n' + out[p][pos:]
    p = 'drivers/soc/mediatek/mtk-dvfsrc-start.c'
    out[p] = replace(out[p], '\tdev_info(&pdev->dev, "E5-ETH-OBS existing DVFSRC START result=%lx\\n", ares.a0);',
                     '\tif (ares.a0)\n\t\treturn dev_err_probe(&pdev->dev, -EIO, "DVFSRC START rejected: %lx\\n", ares.a0);\n\tdev_dbg(&pdev->dev, "DVFSRC START accepted\\n");')
    p = 'drivers/pmdomain/mediatek/mtk-scpsys.c'
    out[p] = replace(out[p], '\tscp->peri = NULL; /* E5 MT6890 has no pericfg phandle. */',
                     '\tscp->peri = NULL;\n\tif (of_find_property(pdev->dev.of_node, "mediatek,pericfg", NULL)) {\n\t\tscp->peri = syscon_regmap_lookup_by_phandle(pdev->dev.of_node,\n\t\t\t\t\t\t     "mediatek,pericfg");\n\t\tif (IS_ERR(scp->peri))\n\t\t\treturn ERR_CAST(scp->peri);\n\t}')
    # MT6890 NETSYS uses SGMII_1_TOP. The separate ETH domain can be
    # requested later by a consumer, but forcing it on at probe times out.
    eth = '\t[MT6890_POWER_DOMAIN_ETH] = {\n\t\t.name = "eth",\n'
    out[p] = replace(out[p], eth, eth + '\t\t.caps = MTK_SCPD_BYPASS_INIT_ON,\n')
    out[p] = replace(out[p], '\t\tif (strcmp(genpd->name,"medsys")==0',
                     '\t\tif (MTK_SCPD_CAPS(scpd, MTK_SCPD_BYPASS_INIT_ON))\n'
                     '\t\t\ton = false;\n'
                     '\t\telse if (strcmp(genpd->name,"medsys")==0')
    return {p: s.encode() for p, s in out.items()}


def reconcile(root, lock):
    data = {}
    for p, row in lock['files'].items():
        rel = Path(p)
        path = root/rel
        if rel.is_absolute() or '..' in rel.parts or any(q.is_symlink() for q in [path, *path.parents]):
            raise ValueError('invalid source path')
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != row['before']:
            raise ValueError('product-init preimage differs: '+p)
        data[p] = raw
    changes = transform(data)
    for p, raw in changes.items():
        if hashlib.sha256(raw).hexdigest() != lock['files'][p]['after']:
            raise ValueError('product-init output differs: '+p)
    for p, raw in changes.items():
        (root/p).write_bytes(raw)
    return [{'path':p, **lock['files'][p]} for p in sorted(changes)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree', type=Path, required=True)
    p.add_argument('--receipt', type=Path, required=True)
    a = p.parse_args()
    if a.receipt.exists():
        raise ValueError('receipt already exists')
    raw = (BASE/'product-init.lock.json').read_bytes()
    changes = reconcile(a.tree, json.loads(raw))
    a.receipt.write_text(json.dumps({'stage':'K3-product-initialization',
        'lock_sha256':hashlib.sha256(raw).hexdigest(), 'changes':changes,
        'hardware_qualified':False}, indent=2)+'\n')


if __name__ == '__main__':
    main()
