#!/usr/bin/env python3
"""Pinned MCUPM layout/reference hardening for an optional future source stage."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy

BASE = Path(__file__).resolve().parent
SOURCE = runpy.run_path(str(BASE.parents[1] / 'source/compose.py'))
NAME = 'drivers/misc/mediatek/mcupm/v2/mcupm_driver.c'
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def function(text, name):
    # Exact whole-file pre/postimages additionally guard these fixed C contexts.
    headers = list(re.finditer(r'(?m)^static int (?:__init )?' + re.escape(name) + r'\(', text))
    if len(headers) != 1:raise ValueError('MCUPM function context differs: ' + name)
    start = headers[0].start()
    end = text.find('\n}\n', start)
    if end < 0:raise ValueError('MCUPM function ending differs: ' + name)
    return text[start:end + 3]


def once(s, old, new):
    if s.count(old) != 1:raise ValueError('MCUPM context is not unique')
    return s.replace(old, new, 1)


def transform(raw):
    text = raw.decode()
    text = once(text, '#include <linux/of.h>', '#include <linux/of.h>\n#include <linux/overflow.h>')
    text = once(text, 'phys_addr_t mcupm_reserve_mem_get_phys(unsigned int id)',
        (BASE/'layout.inc').read_text()+'\nphys_addr_t mcupm_reserve_mem_get_phys(unsigned int id)')
    old = function(text, 'mcupm_assign_memory_block')
    new = once(old, '\tWARN_ON(!(mcupm_mem_base_phys && mcupm_mem_size));',
        '\tret = mcupm_validate_memory_layout(mcupm_mem_base_phys, mcupm_mem_size);\n\tif (ret)\n\t\treturn ret;')
    text = once(text, old, new)
    old = function(text, 'mcupm_map_memory_region')
    new = once(old, '\tunsigned int id;', '\tunsigned int id;\n\tint ret;')
    new = once(new, '\thas_reserved_memory = true;\n', '')
    new = once(new, '\trmem = of_reserved_mem_lookup(rmem_node);',
        '\trmem = of_reserved_mem_lookup(rmem_node);\n\tof_node_put(rmem_node);')
    anchor = '\tmcupm_mem_base_phys = (phys_addr_t) rmem->base;'
    new = once(new, anchor, '\tret = mcupm_validate_memory_layout(rmem->base, rmem->size);\n\tif (ret)\n\t\treturn ret;\n\n'+anchor)
    new = once(new, '\tWARN_ON(!(mcupm_mem_base_phys && mcupm_mem_size));\n', '')
    new = once(new, '\tif (mcupm_assign_memory_block()) {', '\tret = mcupm_assign_memory_block();\n\tif (ret) {')
    new = once(new, '\t\treturn -ENOMEM;\n\t}\n\n\treturn 0;',
        '\t\tiounmap((void __iomem *)(uintptr_t)mcupm_mem_base_virt);\n\t\tmcupm_mem_base_virt = 0;\n\t\treturn ret;\n\t}\n\n\thas_reserved_memory = true;\n\treturn 0;')
    text = once(text, old, new)
    old = function(text, 'mcupm_reserve_mem_of_init')
    anchor = '\tmcupm_mem_base_phys = (phys_addr_t) rmem->base;'
    new = once(old, anchor, '\tif (mcupm_validate_memory_layout(rmem->base, rmem->size))\n\t\treturn -EINVAL;\n\n'+anchor)
    new = once(new, '\tWARN_ON(!(mcupm_mem_base_phys && mcupm_mem_size));\n', '')
    new = once(new, '\tWARN_ON(accumlate_memory_size > mcupm_mem_size);\n', '')
    new = once(new, '\t\tmcupm_reserve_mblock[id].start_virt = mcupm_mem_base_virt +\n\t\t\taccumlate_memory_size;', '\t\t/* No virtual address exists until the probe maps the region. */\n\t\tmcupm_reserve_mblock[id].start_virt = 0;')
    text = once(text, old, new)
    old = function(text, 'mcupm_reserve_memory_init')
    new = once(old, '\thas_reserved_memory = true;', '\tof_node_put(rmem_node);')
    new = once(new, '\tif (mcupm_mem_base_phys == 0)\n\t\treturn -ENOMEM;',
        '\tif (mcupm_validate_memory_layout(mcupm_mem_base_phys, mcupm_mem_size))\n\t\treturn -EINVAL;')
    new = once(new, '\tWARN_ON(accumlate_memory_size > mcupm_mem_size);', '\thas_reserved_memory = true;')
    text = once(text, old, new)
    old = function(text, 'mcupm_device_probe')
    new = old
    for name in ['mcupm_map_memory_region', 'mcupm_reserve_memory_init']:
        new = once(new, 'if ('+name+'()) {\n\t\tpr_info("[MCUPM] Reserved Memory Failed\\n");\n\t\treturn -ENOMEM;',
            'if ((ret = '+name+'())) {\n\t\tpr_info("[MCUPM] Reserved Memory Failed\\n");\n\t\treturn ret;')
    text = once(text, old, new)
    return text.encode()


def prepared(raw):
    lock = json.loads((BASE / 'source.lock.json').read_text())
    if sha((BASE / 'layout.inc').read_bytes()) != lock['layout-helper-sha256']:
        raise ValueError('owned MCUPM layout helper differs')
    if sha(raw) != lock['before']:
        raise ValueError('MCUPM source preimage differs')
    after = transform(raw)
    if sha(after) != lock['after']:
        raise ValueError('MCUPM source postimage differs')
    return after


def prepare(tree):
    if any(p.is_symlink() for p in (tree, *tree.parents)):
        raise ValueError('MCUPM source symlink')
    path = SOURCE['safe_file'](tree, NAME)
    before = path.read_bytes()
    after = prepared(before)
    path.write_bytes(after)
    return {'version': 1, 'fix': 'mcupm-checked-layout-v1', 'source': NAME,
        'before-sha256': sha(before), 'after-sha256': sha(after),
        'layout-helper-sha256': sha((BASE / 'layout.inc').read_bytes()),
        'scope': 'Optional common MT6890 driver source stage; no frozen cohort modification',
        'invalid-declared-memory': 'Refuse before mapping or IPI/PM initialization; preserve the error',
        'absent-shared-memory': 'Retain existing optional logger absence while continuing mandatory PM initialization',
        'early-virtual-addresses': 'Zero until native mapping exists',
        'native-compiler-qualified': False, 'hardware-qualified': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tree', type=Path, required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    args = parser.parse_args()
    if args.receipt.exists():raise ValueError('MCUPM receipt exists')
    args.receipt.write_text(json.dumps(prepare(args.tree), indent=2) + '\n')
