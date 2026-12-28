#!/usr/bin/env python3
"""Offline ELF dependency summary for files copied by read-runtime-inventory.sh.

Reads each file in a private directory (never executes it) and prints one TSV row:
name, sha256, class/machine/type, interpreter, SONAME, RUNPATH/RPATH, NEEDED, and which
NEEDED libraries are themselves in the copied set. Standard library only.

    py -I parse-runtime-elfs.py private\\elf > elf-deps.tsv
"""
import hashlib
import struct
import sys
from pathlib import Path

MACH = {0x28: 'arm', 0xb7: 'aarch64', 0x3e: 'x86_64', 0x08: 'mips'}
TYPES = {1: 'rel', 2: 'exec', 3: 'dyn', 4: 'core'}


def parse(data):
    if data[:4] != b'\x7fELF':
        raise ValueError('not ELF')
    is64, little = data[4] == 2, data[5] == 1
    e = '<' if little else '>'
    if is64:
        etype, mach = struct.unpack_from(e + 'HH', data, 16)
        phoff, shoff = struct.unpack_from(e + 'QQ', data, 32)
        phentsize, phnum, shentsize, shnum = struct.unpack_from(e + 'HHHH', data, 54)
    else:
        etype, mach = struct.unpack_from(e + 'HH', data, 16)
        phoff, shoff = struct.unpack_from(e + 'II', data, 28)
        phentsize, phnum, shentsize, shnum = struct.unpack_from(e + 'HHHH', data, 42)
    segs = []
    for i in range(phnum):
        o = phoff + i * phentsize
        if is64:
            ptype, _, off, vaddr, _, filesz = struct.unpack_from(e + 'IIQQQQ', data, o)
        else:
            ptype, off, vaddr, _, filesz = struct.unpack_from(e + 'IIIII', data, o)
        segs.append((ptype, off, vaddr, filesz))
    interp = next((data[off:off + sz].rstrip(b'\0').decode('ascii', 'replace')
                   for t, off, _, sz in segs if t == 3), '')
    dyn = next(((off, sz) for t, off, _, sz in segs if t == 2), None)
    needed, soname, runpath, strtab = [], '', '', None
    entries = []
    if dyn:
        step = 16 if is64 else 8
        fmt = e + ('qQ' if is64 else 'iI')
        for o in range(dyn[0], dyn[0] + dyn[1], step):
            tag, val = struct.unpack_from(fmt, data, o)
            if tag == 0:
                break
            entries.append((tag, val))
        strva = next((v for t, v in entries if t == 5), None)
        if strva is not None:
            for t, off, vaddr, sz in segs:  # map DT_STRTAB vaddr to file offset via PT_LOAD
                if t == 1 and vaddr <= strva < vaddr + sz:
                    strtab = off + (strva - vaddr)
        def s(v):
            return data[strtab + v:data.index(b'\0', strtab + v)].decode('ascii', 'replace') if strtab is not None else '?'
        for t, v in entries:
            if t == 1:
                needed.append(s(v))
            elif t == 14:
                soname = s(v)
            elif t in (15, 29):
                runpath = s(v)
    return {'class': 'ELF64' if is64 else 'ELF32', 'machine': MACH.get(mach, hex(mach)),
            'type': TYPES.get(etype, str(etype)), 'interp': interp, 'soname': soname,
            'runpath': runpath, 'needed': needed}


def main():
    root = Path(sys.argv[1])
    files = sorted(p for p in root.iterdir() if p.is_file())
    rows, sonames = [], {}
    for p in files:
        data = p.read_bytes()
        try:
            info = parse(data)
        except (ValueError, struct.error, IndexError) as exc:
            info = {'error': str(exc)}
        rows.append((p.name, hashlib.sha256(data).hexdigest(), info))
        if info.get('soname'):
            sonames[info['soname']] = p.name
        base = p.name.rsplit('_', 1)[-1]
        sonames.setdefault(base, p.name)
    print('file\tsha256\tkind\tinterp\tsoname\trunpath\tneeded\tneeded-in-set')
    for name, digest, info in rows:
        if 'error' in info:
            print('%s\t%s\terror: %s\t\t\t\t\t' % (name, digest, info['error']))
            continue
        inset = [n for n in info['needed'] if n in sonames]
        print('\t'.join([name, digest, '%s/%s/%s' % (info['class'], info['machine'], info['type']),
                         info['interp'], info['soname'], info['runpath'], ' '.join(info['needed']),
                         ' '.join(inset)]))


if __name__ == '__main__':
    main()
