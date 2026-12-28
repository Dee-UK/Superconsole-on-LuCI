#!/usr/bin/env python3
"""Stage the common stepper driver in an identified disposable build tree."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent


def prepare(tree):
    dest = tree / 'drivers/misc/gpio-phase-stepper'
    binding = tree / 'Documentation/devicetree/bindings/misc/superconsole,gpio-phase-stepper.yaml'
    kconfig, makefile = (tree / 'drivers/misc' / p for p in ('Kconfig', 'Makefile'))
    prefix = tree / 'Documentation/devicetree/bindings/vendor-prefixes.yaml'
    for p in (dest, binding, kconfig, makefile, prefix):
        if any(x.is_symlink() for x in (p, *p.parents)):
            raise ValueError('source path traverses a symlink')
    if dest.exists() or binding.exists():
        raise ValueError('stepper already staged')
    old = kconfig.read_bytes()
    anchor = b'\nendmenu'
    if old.count(anchor) != 1 or b'GPIO_PHASE_STEPPER' in old:
        raise ValueError('misc Kconfig context differs')
    outputs = {
        kconfig: old.replace(anchor, b'\nsource "drivers/misc/gpio-phase-stepper/Kconfig"\n' + anchor),
        makefile: makefile.read_bytes() + b'\nobj-$(CONFIG_GPIO_PHASE_STEPPER) += gpio-phase-stepper/\n',
        binding: (BASE / binding.name).read_bytes(),
    }
    for name in ('Kconfig', 'Makefile', 'sequence.h', 'stepper-api.h', 'gpio-phase-stepper.c'):
        outputs[dest / name] = (BASE / name).read_bytes()
    data = prefix.read_bytes()
    if b'"^superconsole,.*"' not in data:
        import re
        following = next((m for m in re.finditer(rb'^  "\^([a-z0-9-]+),\.\*":\n', data, re.M)
                          if m[1] > b'superconsole'), None)
        if following is None:
            raise ValueError('vendor prefix context differs')
        outputs[prefix] = data[:following.start()] + b'  "^superconsole,.*":\n    description: SuperConsole project\n' + data[following.start():]
    receipt = {'schema': 1, 'files': {}, 'api-version': 1,
               'hardware-qualified': False, 'board-binding-selected': False}
    for p, raw in outputs.items():
        receipt['files'][str(p.relative_to(tree))] = {
            'before': hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None,
            'after': hashlib.sha256(raw).hexdigest()}
    for p, raw in outputs.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(raw)
    return receipt


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree', type=Path, required=True)
    p.add_argument('--receipt', type=Path, required=True)
    a = p.parse_args()
    if a.receipt.exists():
        raise ValueError('receipt exists')
    a.receipt.write_text(json.dumps(prepare(a.tree), indent=2) + '\n')
