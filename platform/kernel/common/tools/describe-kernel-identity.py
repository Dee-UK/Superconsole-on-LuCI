#!/usr/bin/env python3
"""Bind standard runtime kernel notes and embedded bootstrap to a compiled Image."""
import argparse
import gzip
import hashlib
import json
import lzma
from pathlib import Path
import struct
import subprocess

def sha(data): return hashlib.sha256(data).hexdigest()

def describe(elf, image, system_map, bootstrap, embedded):
    if (len(elf) < 64 or elf[:6] != b'\x7fELF\x02\x01' or
            struct.unpack_from('<H', elf, 16)[0] not in (2, 3) or
            struct.unpack_from('<H', elf, 18)[0] != 183):
        raise ValueError('expected ARM64 executable kernel ELF, never a module')
    offset = struct.unpack_from('<Q', elf, 40)[0]
    stride, count, names_index = struct.unpack_from('<HHH', elf, 58)
    if stride != 64 or not count or names_index >= count or offset+count*stride > len(elf):
        raise ValueError('invalid kernel ELF sections')
    headers = [struct.unpack_from('<IIQQQQIIQQ', elf, offset+i*stride) for i in range(count)]
    def contents(h):
        start, size = h[4:6]
        if start+size > len(elf): raise ValueError('truncated kernel section')
        return elf[start:start+size]
    names = contents(headers[names_index]); notes = None; address = None
    for h in headers:
        if h[0] >= len(names): raise ValueError('invalid kernel section name')
        end = names.find(b'\0', h[0])
        if end < 0: raise ValueError('invalid kernel section string')
        if names[h[0]:end] == b'.notes':
            if notes is not None or h[1] != 7: raise ValueError('ambiguous kernel notes')
            notes = contents(h); address = h[3]
    if not notes: raise ValueError('standard kernel notes absent')
    symbols = {}
    for line in system_map.splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[2] in ('__start_notes', '__stop_notes'):
            symbols[fields[2]] = int(fields[0], 16)
    if symbols != {'__start_notes': address, '__stop_notes': address+len(notes)}:
        raise ValueError('runtime notes boundaries differ')
    raw = gzip.decompress(image)
    if notes not in raw or embedded not in raw:
        raise ValueError('kernel notes/bootstrap not carried by Image')
    position = 0; build_ids = []
    while position+12 <= len(notes):
        n, d, kind = struct.unpack_from('<III', notes, position); position += 12
        name = notes[position:position+n]; position += (n+3)&~3
        data = notes[position:position+d]; position += (d+3)&~3
        if position > len(notes): raise ValueError('truncated kernel note')
        if name == b'GNU\0' and kind == 3:
            if len(data) not in (20, 32): raise ValueError('unknown kernel build-id')
            build_ids.append(data.hex())
    if position != len(notes): raise ValueError('trailing malformed kernel note')
    if len(build_ids) != 1: raise ValueError('ambiguous GNU kernel build-id')
    if embedded.startswith(b'\x1f\x8b'):
        cpio = gzip.decompress(embedded); compression = 'gzip'
    elif embedded.startswith(b'070701'):
        cpio = embedded; compression = 'none'
    elif embedded.startswith(bytes.fromhex('28b52ffd')):
        # zstd is already a pinned host tool in the existing scbuild environments.
        cpio = subprocess.check_output(['zstd', '-dc'], input=embedded); compression = 'zstd'
    else:
        cpio = lzma.decompress(embedded); compression = 'lzma'
    if cpio != bootstrap:
        raise ValueError('embedded bootstrap differs from qualified input')
    return notes, {'version': 1, 'kernel-image-sha256': sha(image), 'vmlinux-sha256': sha(elf),
        'gnu-build-id': build_ids[0], 'notes-sha256': sha(notes), 'notes-bytes': len(notes),
        'runtime-interface': '/sys/kernel/notes', 'runtime-check': 'sha256sum of the complete notes file',
        'bootstrap-sha256': sha(bootstrap), 'embedded-bootstrap-sha256': sha(embedded),
        'bootstrap-compression': compression, 'bootstrap-exactly-carried-by-image': True,
        'hardware-qualified': False, 'deployment-authorised': False}

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('vmlinux', 'image', 'system-map', 'bootstrap', 'embedded', 'notes', 'output'):
        p.add_argument('--'+name, type=Path, required=True)
    a = p.parse_args()
    if a.output.exists() or a.notes.exists(): raise ValueError('identity output exists')
    notes, result = describe(a.vmlinux.read_bytes(), a.image.read_bytes(), a.system_map.read_text(),
                             a.bootstrap.read_bytes(), a.embedded.read_bytes())
    a.notes.write_bytes(notes); a.output.write_text(json.dumps(result, indent=2)+'\n')
