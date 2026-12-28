#!/usr/bin/env python3
"""Propagate NAND runtime-PM failure before controller access; retain write guards."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

BASE = Path(__file__).resolve().parent
FUNCTION = runpy.run_path(str(BASE.parents[2]/'power/consumer/prepare.py'))['function']
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def function(text, name):
    # The shared extractor accepts static int/void functions. Visibility is
    # immaterial to source-body extraction, so normalize global entry points.
    if name == 'nand_sync': text = text.replace('\nvoid nand_sync(', '\nstatic void nand_sync(')
    if name == 'nand_write_oob': text = text.replace('\nint nand_write_oob(', '\nstatic int nand_write_oob(')
    result = FUNCTION(text, name)
    if name == 'nand_sync': result = result.replace('static void nand_sync(', 'void nand_sync(', 1)
    if name == 'nand_write_oob': result = result.replace('static int nand_write_oob(', 'int nand_write_oob(', 1)
    return result


def transform(raw):
    lock = json.loads((BASE/'source.lock.json').read_text())
    if sha(raw) != lock['before']: raise ValueError('qualified NAND source preimage required')
    text = raw.decode(); owned = (BASE/'native.inc').read_text()
    for name in ['nandx_get_device', 'nand_read', 'nand_write', 'nand_sync']:
        text = text.replace(function(text, name), function(owned, name), 1)
    release = function(text, 'nandx_release_device')
    text = text.replace(release, release+'\n'+function(owned, 'nandx_get_oob_device'), 1)
    # The remaining int/ssize_t entry points already have a local ret variable.
    before = '\tnandx_get_device(mtd);'
    # Full pre/postimage identities cover the caller inventory; do not maintain
    # a second hardcoded count alongside the qualified source.
    text = text.replace(before, '\tret = nandx_get_device(mtd);\n\tif (ret)\n\t\treturn ret;')
    for name in ['nand_read_oob', 'nand_write_oob']:
        anchor = '\nint '+name+'('
        start = text.index(anchor); end = text.index('\n}\n', start)
        body = text[start:end]
        if name == 'nand_read_oob':
            allocation = '\tif (nandx_read_buffer == NULL)\n\t\tnandx_read_buffer = kmalloc(2*mtd->writesize, GFP_KERNEL);\n\tif (nandx_read_buffer == NULL)\n\t\treturn -ENOMEM;\n'
        else:
            allocation = '\tif (nandx_write_buffer == NULL) {\n\t\tnandx_write_buffer = kmalloc(2*mtd->writesize, GFP_KERNEL);\n\t\tif (nandx_write_buffer == NULL)\n\t\t\treturn -ENOMEM;\n\t}\n'
        if allocation not in body: raise ValueError('NAND OOB allocation context differs')
        body = body.replace(allocation, '', 1)
        body = body.replace('\tret = nandx_get_device(mtd);', '\tops->retlen = ops->oobretlen = 0;\n\tret = nandx_get_device(mtd);', 1)
        body = body.replace('nandx_get_device(mtd)', 'nandx_get_oob_device(mtd, '+('false' if name == 'nand_read_oob' else 'true')+')', 1)
        if name == 'nand_write_oob':
            failure = '\t\t\tif (!opage)\n\t\t\t\treturn -ENOMEM;'
            if body.count(failure) != 1: raise ValueError('NAND OOB queue allocation differs')
            body = body.replace(failure, '\t\t\tif (!opage) {\n\t\t\t\tret = -ENOMEM;\n\t\t\t\tgoto write_oob_end;\n\t\t\t}')
            body = body.replace('\n\tnandx_release_device(mtd);', '\nwrite_oob_end:\n\tnandx_release_device(mtd);', 1)
        text = text[:start]+body+text[end:]
    # PMT parsing invokes checked MTD read/isbad callbacks. Establish runtime PM
    # first, holding the manually enabled clocks through all probe publication.
    pm = ('\tpm_runtime_set_active(&pdev->dev);\n'
          '\tpm_runtime_set_autosuspend_delay(&pdev->dev, 50);\n'
          '\tpm_runtime_use_autosuspend(&pdev->dev);\n'
          '\tpm_runtime_enable(&pdev->dev);\n')
    if text.count(pm) != 1: raise ValueError('native probe PM boundary differs')
    text = text.replace(pm, '', 1)
    anchor = '\tret = mtd_device_parse_register(mtd, part_types, NULL, NULL, 0);'
    if text.count(anchor) != 1: raise ValueError('native PMT registration differs')
    setup = ('\tret = pm_runtime_set_active(&pdev->dev);\n'
             '\tif (ret)\n\t\tgoto release_mtd;\n'
             '\tpm_runtime_get_noresume(&pdev->dev);\n'
             '\tpm_runtime_set_autosuspend_delay(&pdev->dev, 50);\n'
             '\tpm_runtime_use_autosuspend(&pdev->dev);\n'
             '\tpm_runtime_enable(&pdev->dev);\n\n')
    text = text.replace(anchor, setup + anchor, 1)
    text = text.replace('\t\tmtd_device_unregister(mtd);\n\t\tgoto release_mtd;',
                        '\t\tgoto unregister_mtd;', 1)
    old = '\t\tpr_info("failed to create attribute group\\n");\n\t\tgoto release_mtd;'
    if text.count(old) != 1: raise ValueError('native sysfs unwind differs')
    text = text.replace(old, old.replace('goto release_mtd;', 'goto unregister_mtd;'), 1)
    anchor = '\n\treturn 0;\n\nrelease_mtd:'
    if text.count(anchor) != 1: raise ValueError('native probe completion differs')
    text = text.replace(anchor, '\n\tpm_runtime_mark_last_busy(&pdev->dev);\n'
                        '\tpm_runtime_put_autosuspend(&pdev->dev);\n\treturn 0;\n\n'
                        'unregister_mtd:\n\tmtd_device_unregister(mtd);\n'
                        '\tpm_runtime_disable(&pdev->dev);\n'
                        '\tpm_runtime_put_noidle(&pdev->dev);\n'
                        '\tpm_runtime_set_suspended(&pdev->dev);\n\nrelease_mtd:', 1)
    text = text.replace('disable_clk:\n\tpm_runtime_disable(&pdev->dev);', 'disable_clk:', 1)
    result = text.encode()
    if sha(result) != lock['after']: raise ValueError('NAND source postimage differs')
    return result


def prepare(tree, receipt):
    lock = json.loads((BASE/'source.lock.json').read_text()); path = tree/lock['source']
    if receipt.exists() or any(p.is_symlink() for p in [path, *path.parents]): raise ValueError('preserve source/evidence identity')
    before = path.read_bytes(); after = transform(before); path.write_bytes(after)
    receipt.write_text(json.dumps({'version': 1, 'source': lock['source'], 'before': sha(before), 'after': sha(after),
                                   'checked-NAND-power-acquisition': True, 'ordinary-MTD-write-protection-changed': False,
                                   'NAND-scope-guards-changed': False, 'hardware-accessed': False}, indent=2)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--tree', type=Path, required=True)
    p.add_argument('--receipt', type=Path, required=True); a = p.parse_args(); prepare(a.tree, a.receipt)
