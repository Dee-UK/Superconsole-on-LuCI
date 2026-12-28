#!/usr/bin/env python3
"""Stage the common RGB driver in a fresh, CAS-identified kernel source tree."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent


def prepare(tree):
    dest = tree / 'drivers/leds/spi-rgb-chain'
    binding = tree / 'Documentation/devicetree/bindings/leds/superconsole,spi-rgb-chain.yaml'
    kconfig = tree / 'drivers/leds/Kconfig'
    makefile = tree / 'drivers/leds/Makefile'
    for p in (dest, binding, kconfig, makefile):
        if any(x.is_symlink() for x in (p, *p.parents)):
            raise ValueError('source path traverses a symlink')
    if dest.exists() or binding.exists():
        raise ValueError('RGB driver already staged')
    anchor = '\nendif # NEW_LEDS'
    old_kconfig, old_makefile = kconfig.read_bytes(), makefile.read_bytes()
    text = old_kconfig.decode()
    if text.count(anchor) != 1 or 'LEDS_SPI_RGB_CHAIN' in text:
        raise ValueError('LED Kconfig context differs')
    text = text.replace(anchor, '\nsource "drivers/leds/spi-rgb-chain/Kconfig"\n' + anchor)
    outputs = {kconfig: text.encode(), makefile: old_makefile + b'\nobj-$(CONFIG_LEDS_SPI_RGB_CHAIN) += spi-rgb-chain/\n',
               binding: (BASE / binding.name).read_bytes()}
    for name in ('Kconfig', 'Makefile', 'encoding.h', 'leds-spi-rgb-chain.c'):
        outputs[dest / name] = (BASE / name).read_bytes()
    prefix = tree / 'Documentation/devicetree/bindings/vendor-prefixes.yaml'
    prefix_data = prefix.read_bytes()
    if b'"^superconsole,.*"' not in prefix_data:
        import re
        matches = list(re.finditer(rb'^  "\^([a-z0-9-]+),\.\*":\n', prefix_data, re.M))
        following = next((m for m in matches if m[1] > b'superconsole'), None)
        if following is None or prefix.is_symlink():
            raise ValueError('vendor prefix context differs')
        outputs[prefix] = prefix_data[:following.start()] + b'  "^superconsole,.*":\n    description: SuperConsole project\n' + prefix_data[following.start():]
    receipt = {'schema': 1, 'files': {}, 'native-interfaces': ['LED class brightness/triggers', 'multicolor multi_index/multi_intensity'],
               'animation-policy-in-driver': False, 'hardware-qualified': False, 'deployment-authorised': False}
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
