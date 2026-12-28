#!/usr/bin/env python3
"""Check the packaged RG600L ELF inputs against the image's native ARM64 loader."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

HERE = Path(__file__).resolve().parent


def elf_interpreter(binary):
    data = binary.read_bytes()
    if len(data) < 64 or data[:6] != b'\x7fELF\x02\x01' or struct.unpack_from('<H', data, 18)[0] != 183:
        raise ValueError(f'{binary.name}: expected a little-endian ARM64 ELF')
    phoff = struct.unpack_from('<Q', data, 32)[0]
    entsize, count = struct.unpack_from('<HH', data, 54)
    if entsize != 56 or phoff + entsize * count > len(data):
        raise ValueError(f'{binary.name}: invalid ELF program-header table')
    for table_offset in range(phoff, phoff + entsize * count, entsize):
        kind, _, offset, _, _, size, _, _ = struct.unpack_from('<II6Q', data, table_offset)
        if kind == 3:  # PT_INTERP
            if not size or offset + size > len(data) or data[offset + size - 1] != 0:
                raise ValueError(f'{binary.name}: invalid ELF interpreter field')
            return data[offset:offset + size - 1].decode('ascii')
    raise ValueError(f'{binary.name}: no embedded ELF interpreter')


def verify(root):
    runtime = root / 'usr/lib/modem-runtime/rg600l'
    reference = json.loads((HERE / 'r43-runtime-reference.json').read_text())
    apn = json.loads((HERE / 'PROVENANCE.json').read_text())['default_apn']
    catalog = root / apn['path']
    if not catalog.is_file() or hashlib.sha256(catalog.read_bytes()).hexdigest() != apn['sha256']:
        raise ValueError('stock RG600L carrier defaults differ')
    for name, meta in reference['files'].items():
        restored = runtime / name
        if restored.is_symlink() or hashlib.sha256(restored.read_bytes()).hexdigest() != meta['sha256']:
            raise ValueError(f'{name}: packaged runtime ELF differs')
    for name, target in reference['aliases'].items():
        if (runtime / name).resolve(strict=True) != runtime / target:
            raise ValueError(f'{name}: packaged runtime alias differs')

    for library in ('libqlril.so', 'libqlnet.so', 'libmipc_msg.so'):
        source = f'usr/lib/{library}'
        installed = root / source
        if installed.is_symlink() or hashlib.sha256(installed.read_bytes()).hexdigest() != reference['files'][source]['sha256']:
            raise ValueError(f'{source}: common SDK identity path differs')

    backend = root / 'usr/libexec/superconsole/radio-config'
    if not backend.is_file() or not backend.stat().st_mode & 0o111:
        raise ValueError('five-mode T750 helper is absent')

    loader = root / 'lib/ld-musl-aarch64.so.1'
    if not loader.resolve(strict=True).is_relative_to(root):
        raise ValueError('musl loader escapes the image root')
    search = ':'.join(str(p) for p in (runtime / 'lib', runtime / 'usr/lib', root / 'lib', root / 'usr/lib'))
    interpreter = '/lib/ld-musl-aarch64.so.1'
    # rg600l-exec preloads this for ql_datacall (libqlnet fixed-length fields).
    adapter = root / 'usr/lib/superconsole/libql-param-adapter.so'
    if not adapter.is_file() or adapter.is_symlink():
        raise ValueError('ql_datacall parameter adapter is absent')
    # Native EIF confirmation helper; it dlopens /usr/lib/libmipc_msg.so (checked above).
    confirmer = root / 'usr/libexec/superconsole/rg600l-eif-confirm'
    if not confirmer.is_file() or confirmer.is_symlink() or not confirmer.stat().st_mode & 0o111:
        raise ValueError('EIF confirmation helper is absent')
    if elf_interpreter(confirmer) != interpreter:
        raise ValueError('EIF confirmation helper: musl interpreter differs')
    tested = []
    for name in reference['entry_points']:
        if not name.startswith('usr/bin/'):
            continue
        binary = runtime / name
        if elf_interpreter(binary) != interpreter:
            raise ValueError(f'{name}: embedded musl interpreter differs')
        env = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'LD_LIBRARY_PATH': search}
        if name == 'usr/bin/ql_datacall':
            env['LD_PRELOAD'] = str(adapter)
        result = subprocess.run([str(loader), '--list', str(binary)],
                                capture_output=True, text=True, timeout=15, check=False,
                                env=env)
        if result.returncode:
            raise ValueError(f'{name}: native loader refused this ELF\n{result.stderr}')
        # musl lists its own libc mapping under the ELF interpreter name,
        # even when invoked by its absolute path inside the extracted image.
        mapping = re.search(r'^\s*' + re.escape(interpreter) + r' \((0x[0-9a-f]+)\)$',
                            result.stdout, re.M)
        dependencies = re.findall(r'^\s*(\S+) => (\S+) \((0x[0-9a-f]+)\)$', result.stdout, re.M)
        for soname, dependency, address in dependencies:
            if (soname == 'libc.so' and dependency == interpreter
                    and mapping and address == mapping[1]):
                continue
            if not Path(dependency).resolve(strict=True).is_relative_to(root):
                raise ValueError(f'{name}: dependency outside image root: {dependency}')
        tested.append(name)
    return {'schema': 1, 'scope': 'ARM64 musl loader only', 'executed_programs': False,
            'entry_points_verified': tested, 'hardware_qualified': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.root.resolve()), indent=2))
