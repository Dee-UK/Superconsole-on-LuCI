#!/usr/bin/env python3
"""Derive the stock fan GPIO allocation from exact private kernel/DT/module inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct
import zlib

BASE = Path(__file__).resolve().parents[1]
common = BASE.parent/'common/tools'
properties = runpy.run_path(str(common/'fdt.py'))['properties']
imports = runpy.run_path(str(common/'verify-cohort.py'))['symbol_imports']
sha = lambda data: hashlib.sha256(data).hexdigest()


def callers(image, target):
    result = []
    for pos in range(0, len(image)-3, 4):
        word = struct.unpack_from('<I', image, pos)[0]
        if word & 0xfc000000 != 0x94000000: continue
        delta = word & 0x3ffffff
        if delta & 0x2000000: delta -= 0x4000000
        if pos+delta*4 == target: result.append(pos)
    return result


def derive(directory):
    lock = json.loads((BASE/'fan-source.lock.json').read_text())
    raw = {}
    for name, digest in lock['inputs'].items():
        p = directory/name
        if any(n.is_symlink() for n in (p, *p.parents)): raise ValueError('symlink stock evidence')
        raw[name] = p.read_bytes()
        if sha(raw[name]) != digest: raise ValueError('stock fan evidence differs: '+name)
    image = raw['Image.private.bin']
    # These decoded stock instructions set base=-1, load the SoC npins into
    # chip.ngpio, and start dynamic allocation at 512-ngpio. No code is executed.
    instructions = {0x3c0b3c: 0x12800001, 0x3c0b40: 0xb9008801,
                    0x3c0b50: 0xb9401021, 0x3c0b54: 0x79011801,
                    0x3c7284: 0x52804017, 0x3c7294: 0x4b0202f7}
    if any(struct.unpack_from('<I', image, at)[0] != word for at, word in instructions.items()):
        raise ValueError('stock GPIO allocator interpretation differs')
    count = struct.unpack_from('<I', image, 0xbd1478+16)[0]
    if count != 244: raise ValueError('stock controller count differs')
    core_calls = callers(image, 0x3c70a4)
    if core_calls != [0x3c0b6c, 0x3c77f4, 0x3c8524, 0x5d4e80]:
        raise ValueError('unexpected built-in GPIO registration path')
    if callers(image, 0x3c77a0) != [0x3cb72c] or callers(image, 0x3c8494):
        raise ValueError('unexpected GPIO wrapper registration consumer')
    nodes = properties(raw['stock.dtb.private'])
    providers = [(p, v) for p, v in nodes.items() if 'gpio-controller' in v]
    if len(providers) != 1 or providers[0][0] != '/pinctrl@10005000' or providers[0][1]['compatible'] != b'mediatek,mt68xx-pinctrl\0':
        raise ValueError('stock controller graph differs')
    for values in nodes.values():
        compatibles = values.get('compatible', b'').split(b'\0')
        if any(v in (b'arm,vexpress-sysreg', b'basic-mmio-gpio', b'pinctrl-single') for v in compatibles):
            raise ValueError('another compiled GPIO provider can bind')
    config_at = image.index(b'IKCFG_ST')+8
    config = zlib.decompress(image[config_at:], 31).decode()
    enabled = sorted(line for line in config.splitlines()
                     if line.startswith('CONFIG_GPIO') and line.endswith(('=y', '=m')))
    if enabled != lock['enabled-gpio-settings']:
        raise ValueError('stock GPIO feature inventory differs')
    inventory = {}
    for p in sorted((directory/'modules').iterdir()):
        if p.is_symlink() or not p.is_file() or p.suffix!='.ko':
            raise ValueError('unexpected stock module inventory entry')
        data = p.read_bytes(); inventory[p.name] = sha(data)
        strong, weak, _ = imports(data)
        if any('gpiochip_add' in name for name in strong | weak):
            raise ValueError('stock module can add another GPIO provider')
    inventory_sha = sha(json.dumps(inventory, sort_keys=True, separators=(',', ':')).encode())
    if len(inventory) != 153 or inventory_sha != lock['module-inventory-sha256']:
        raise ValueError('stock module evidence inventory differs')
    script = raw['fan-init.private'].decode()
    for expected in ('echo 277 > /sys/class/gpio/export',
                     'echo 1 > /sys/class/gpio/gpio277/value',
                     'echo 0 > /sys/class/gpio/gpio277/value'):
        if expected not in script: raise ValueError('stock enable semantics differ')
    base = 512-count
    return {'schema': 1, 'scope': 'source-derived stock allocation; no device access',
            'inputs': lock['inputs'], 'module-inventory-sha256': inventory_sha,
            'derivation-tool-sha256': sha(Path(__file__).read_bytes()),
            'elf-import-reader-sha256': sha((common/'verify-cohort.py').read_bytes()),
            'fdt-reader-sha256': sha((common/'fdt.py').read_bytes()),
            'gpio-controller': '/pinctrl@10005000', 'stock-controller-lines': count,
            'stock-dynamic-base-derived': base, 'stock-global-gpio': 277,
            'native-controller-line-derived': 277-base, 'active-low': False,
            'pwm-channel': 3, 'pwm-period-ns': 1000000,
            'derivation': 'Exact stock allocator + sole binding controller + complete stock module inventory + stock enable/disable script',
            'hardware-qualified': False, 'deployment-authorised': False,
            'limits': ['No stock runtime gpiochip-base capture or fan actuation in this packet',
                       'Physical polarity, cooling, sequencing, reboot and thermal policy still need an authorised trial',
                       'Native global numbering differs; use controller-relative DT descriptors only']}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--evidence', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists(): raise ValueError('output exists')
    a.output.write_text(json.dumps(derive(a.evidence), indent=2)+'\n')
