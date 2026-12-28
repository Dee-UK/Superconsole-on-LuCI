#!/usr/bin/env python3
"""Check actual packaged target workers; describe paths open no modem or vendor library."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--payload', type=Path, required=True)
p.add_argument('--readelf', type=Path, required=True)
p.add_argument('--loader', type=Path, required=True)
p.add_argument('--report', type=Path, required=True)
a = p.parse_args()
base = a.payload / 'usr/libexec/modem-t830/workers'
names = {'t830-observer', 't830-session', 't830-radio-at', 't830-measurements'}
expected = {'usr/libexec/modem-t830/workers/' + n for n in names}
# Native apk extract records its exact file inventory alongside the payload.
# Permit only this named bookkeeping file, and verify it lists only our workers.
inventory = a.payload / 'lib/apk/packages/superconsole-t830-helpers.list'
assert not any(f.is_symlink() for f in a.payload.rglob('*')), 'unexpected symlink'
assert {line.lstrip('/') for line in inventory.read_text().splitlines() if line} == expected
files = [f for f in a.payload.rglob('*') if f.is_file() and f != inventory]
assert {f.relative_to(a.payload).as_posix() for f in files} == expected, 'unexpected payload (headers, libraries and old initializer must be absent)'
forbidden = {'system', 'popen', 'execl', 'execv', 'execve', 'fork', 'vfork', 'ioctl',
             'socket', 'connect', 'sendto', 'ubus_invoke', 'uci_set', 'uci_commit',
             'if_nametoindex', 'mount', 'umount', 'unshare', 'setns', 'chroot'}
report = {}
for name in sorted(names):
    path = base / name
    raw = path.read_bytes()
    assert raw[:4] == b'\x7fELF' and raw[4:6] == b'\x02\x01'
    assert struct.unpack_from('<H', raw, 18)[0] == 183, 'not AArch64'
    dynamic = subprocess.check_output([str(a.readelf), '-d', str(path)], text=True)
    needed = re.findall(r'\(NEEDED\).*\[([^]]+)\]', dynamic)
    assert needed and set(needed) <= {'libc.so', 'libgcc_s.so.1'}, (name, needed)
    symbols = subprocess.check_output([str(a.readelf), '--symbols', '--use-dynamic', '--wide', str(path)], text=True)
    imported = {fields[7].split('@')[0] for line in symbols.splitlines()
                if len(fields := line.split()) >= 8 and fields[6] == 'UND'
                and fields[4] in {'GLOBAL', 'WEAK'}}
    assert {'dlopen', 'dlsym'} <= imported, (name, 'missing dynamic imports', symbols)
    assert not (imported & forbidden), (name, imported & forbidden)
    report[name] = {'sha256': hashlib.sha256(raw).hexdigest(), 'needed': needed,
                    'undefined_symbols': sorted(imported)}

for name in ['t830-observer', 't830-session']:
    out = subprocess.check_output([str(a.loader), '--library-path', str(a.loader.parent),
                                   str(base / name), '--describe'], text=True, timeout=5)
    desc = json.loads(out)
    if name == 't830-observer':
        reference = json.loads((Path(__file__).resolve().parents[1] / 'ABI.json').read_text())['api_reference']
        assert desc['api_reference'] == reference
        assert desc['writes_enabled'] is False and desc['hardware_qualified'] is False
    else:
        assert desc['host_network_owner'] == 'OpenWrt'
    report[name]['target_describe'] = desc

a.report.write_text(json.dumps({'passed': True, 'workers': report, 'device_access': False,
                               'vendor_library_executed': False}, indent=2) + '\n')
print('PASS four packaged AArch64 workers, declared libc scope, no host management imports; target-musl describe works')
