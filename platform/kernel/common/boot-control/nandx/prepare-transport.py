#!/usr/bin/env python3
"""Compose the optional scoped NAND backend over qualified PM/read primitives."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

BASE = Path(__file__).resolve().parent
sha = lambda b: hashlib.sha256(b).hexdigest()
PM = runpy.run_path(str(BASE.parents[1]/'storage/mediatek/nandx-pm/prepare.py'))
READ = runpy.run_path(str(BASE/'prepare.py'))
FRONT = runpy.run_path(str(BASE.parent/'prepare-native.py'))


def transform(name, raw):
    text = raw.decode()
    if name == 'core/core_io.c':
        anchor = '#include "e5-nand-safe-core.inc"'
        text = text.replace(anchor, '#include "lk-ab0-scope.h"\n#ifdef CONFIG_SC_LK_AB0_NANDX\n#include "lk-ab0-scope.inc"\n#endif\n\n'+anchor, 1)
        guard = '\tif (offset < 0x13600000ULL || offset >= 0x17600000ULL ||\n\t    len > 0x17600000ULL - offset)\n\t\treturn -EROFS;\n\tif (!atomic_read(&e5_ubi_a_armed))\n\t\treturn -EPERM;\n'
        if text.count(guard) != 2: raise ValueError('qualified core mutation guards required')
        for operation in ('false, data, oob', 'true, NULL, NULL'):
            wrapped = '\tif (!nandx_ab0_allows(offset, len, '+operation+')) {\n'+''.join('\t'+s+'\n' for s in guard.rstrip('\n').splitlines())+'\t}\n'
            text = text.replace(guard, wrapped, 1)
    elif name == 'core/e5-nand-safe-core.inc':
        text = text.replace('if (!atomic_read(&e5_ubi_a_armed))', 'if (!atomic_read(&e5_ubi_a_armed) && !nandx_ab0_session())', 1)
        guard = '\t\tif (ops[i].row < E5_SAFE_FIRST_ROW || ops[i].row >= E5_SAFE_END_ROW)\n\t\t\treturn -EROFS;'
        if text.count(guard) != 1: raise ValueError('qualified page-engine guard required')
        text = text.replace(guard, '\t\tif (!((ops[i].row >= E5_SAFE_FIRST_ROW && ops[i].row < E5_SAFE_END_ROW) &&\n\t\t      atomic_read(&e5_ubi_a_armed)) &&\n\t\t    (count != 1 || !nandx_ab0_allows((u64)ops[i].row * 4096, ops[i].len,\n\t\t\t\t\t\t false, ops[i].data, ops[i].oob)))\n\t\t\treturn -EROFS;', 1)
    elif name == 'core/e5-nand-ubi-erase.inc':
        text = text.replace('if (!atomic_read(&e5_ubi_a_armed))', 'if (!atomic_read(&e5_ubi_a_armed) && !nandx_ab0_session())', 1)
        guard = '\t\tif (ops[i].row < E5_SAFE_FIRST_ROW ||\n\t\t    ops[i].row >= E5_SAFE_END_ROW)\n\t\t\treturn -EROFS;'
        if text.count(guard) != 1: raise ValueError('qualified erase-engine guard required')
        text = text.replace(guard, '\t\tif (!((ops[i].row >= E5_SAFE_FIRST_ROW && ops[i].row < E5_SAFE_END_ROW) &&\n\t\t      atomic_read(&e5_ubi_a_armed)) &&\n\t\t    (count != 1 || !nandx_ab0_allows((u64)ops[i].row * 4096, ops[i].len,\n\t\t\t\t\t\t true, NULL, NULL)))\n\t\t\treturn -EROFS;', 1)
    elif name == 'driver/kernel/driver.c':
        anchor = '\tstruct mutex lock;\n};'
        if text.count(anchor) != 1: raise ValueError('native controller state differs')
        text = text.replace(anchor, '\tstruct mutex lock;\n#ifdef CONFIG_SC_LK_AB0_NANDX\n\tbool ab0_resources;\n#endif\n};', 1)
        anchor = '#include "e5-nand-ubi-mtd.inc"'
        text = text.replace(anchor, anchor+'\n#ifdef CONFIG_SC_LK_AB0_NANDX\n#include "lk-ab0-backend.inc"\n#include "lk-ab0-binding.inc"\n#endif', 1)
        anchor = '\n\tpm_runtime_mark_last_busy(&pdev->dev);\n\tpm_runtime_put_autosuspend(&pdev->dev);\n\treturn 0;\n\nunregister_mtd:'
        if text.count(anchor) != 1: raise ValueError('native probe tail differs')
        text = text.replace(anchor, '\n#ifdef CONFIG_SC_LK_AB0_NANDX\n\t{\n\t\tint ab0_ret = nandx_ab0_attach(pdev, mtd);\n\t\tif (ab0_ret)\n\t\t\tdev_warn(&pdev->dev, "LK boot-success provider unavailable: %d\\n", ab0_ret);\n\t}\n#endif\n'+anchor, 1)
        anchor = '\tstruct nandx_nfc *nfc;\n\n\tmtd_device_unregister(mtd);'
        if text.count(anchor) != 1: raise ValueError('native remove boundary differs')
        text = text.replace(anchor, '\tstruct nandx_nfc *nfc;\n\n#ifdef CONFIG_SC_LK_AB0_NANDX\n\tnandx_ab0_detach(pdev, mtd);\n#endif\n\tmtd_device_unregister(mtd);', 1)
    elif name == 'Nandx.mk':
        text += '\n# Shared protected boot-control headers, no feature selection.\nccflags-y += -I$(srctree)/drivers/nvmem\n'
    else: raise ValueError('unknown source composition member')
    return text.encode()


def prepare(tree, out):
    if out.exists(): raise ValueError('preserve prior transport evidence')
    # Fresh job trees only. Reuse the maintained prerequisites, not copied fixes.
    lock = json.loads((BASE/'transport-source.lock.json').read_text())
    n = tree/'drivers/mtd/nandx'
    for name, pin in lock['original'].items():
        p = n/name
        if any(x.is_symlink() for x in [p, *p.parents]) or sha(p.read_bytes()) != pin:
            raise ValueError('original NAND input differs: '+name)
    pm_receipt = out.with_name(out.name+'.pm.json'); read_receipt = out.with_name(out.name+'.read.json')
    PM['prepare'](tree, pm_receipt); READ['prepare'](tree, read_receipt)
    frontend = FRONT['prepare'](tree)
    pending = {}
    for name, pins in lock['transforms'].items():
        p = n/name; raw = p.read_bytes()
        if sha(raw) != pins['before']: raise ValueError('composed preimage differs: '+name)
        changed = transform(name, raw)
        if sha(changed) != pins['after']: raise ValueError('transport postimage differs: '+name)
        pending[p] = changed
    copies = {n/'core/lk-ab0-scope.inc': BASE/'scope.inc', n/'include/internal/lk-ab0-scope.h': BASE/'scope.h',
              n/'include/internal/lk-ab0-nandx.h': BASE/'preflight.h',
              n/'driver/kernel/lk-ab0-backend.inc': BASE/'backend.inc',
              n/'driver/kernel/lk-ab0-binding.inc': BASE/'binding.inc',
              tree/'drivers/nvmem/Kconfig.sc-lk-ab0': BASE.parent/'Kconfig'}
    for target, owned in copies.items():
        if target.exists() or target.is_symlink(): raise ValueError('preserve existing source: '+str(target))
        pending[target] = owned.read_bytes()
    for name, suffix in [('Kconfig', '\nsource "drivers/nvmem/Kconfig.sc-lk-ab0"\n'),
                         ('Makefile', '\n'+(BASE.parent/'Makefile').read_text())]:
        p = tree/'drivers/nvmem'/name; raw = p.read_bytes()
        if b'SC_LK_AB0' in raw or b'Kconfig.sc-lk-ab0' in raw: raise ValueError('boot source already wired')
        pending[p] = raw + suffix.encode()
    for p, raw in pending.items(): p.write_bytes(raw)
    out.write_text(json.dumps({'version': 1, 'source-sha256': {str(p.relative_to(tree)): sha(raw) for p, raw in pending.items()},
                              'frontend': frontend, 'prerequisites': [json.loads(pm_receipt.read_text()), json.loads(read_receipt.read_text())],
                              'ordinary-MTD-flags-and-public-writers-unchanged': True, 'feature-default-off': True,
                              'native-NAND-backend-source-implemented': True, 'DT-or-cohort-selected': False,
                              'hardware-accessed': False}, indent=2)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--tree', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True); a = p.parse_args(); prepare(a.tree, a.out)
