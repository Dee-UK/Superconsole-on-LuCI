"""Build a stock E5 extraction plan locally. Only offsets and loader edits ship."""
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import zlib

ROM = '180b043553c698e78269531981e94040cd33b1e5c2e755b91f3c407797406638'
DRIVER = 'lib/modules/5.4.238/mt_wifi.ko'
# Absolute file ranges of the three firmware arrays in this exact stock module.
WIFI = {
    'rom_patch': (5502760, 144544, '2d57b570baeeb4c6d00410e1c457892ba2be9a20ecdca34d0a3672fd21dbcb2a'),
    'wa': (5775512, 113888, 'eefe6b872189c5d7626bb1ce6a878b5e02c90e2169f3d0a4ea303c469f98d9bd'),
    'wm': (5889400, 1260972, '5b42d21aefd8e7c568ac899777f1dded72168f587339aaee2ec80e95ecc8a533'),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def layout(data):
    require(data[:6] == b'\x7fELF\x02\x01' and data[18:20] == b'\xb7\0', 'expected AArch64 ELF')
    ph, sh = struct.unpack_from('<QQ', data, 32)
    psz, pn, ssz, sn, si = struct.unpack_from('<HHHHH', data, 54)
    strings = struct.unpack_from('<Q', data, sh+si*ssz+24)[0]
    parts = dict(ELF=(0,64), PH=(ph,psz*pn), SH=(sh,ssz*sn))
    for i in range(sn):
        name, kind, _, _, offset, length = struct.unpack_from('<IIQQQQ', data, sh+i*ssz)
        if kind == 8 or not length:  # SHT_NOBITS
            continue
        key = data[strings+name:].split(b'\0',1)[0].decode()
        require(key not in parts and offset+length <= len(data), 'invalid ELF section')
        parts[key] = (offset,length)
    return parts


def relocation(source, target):
    """Reproduce our compatibility layout without embedding any program sections."""
    a, b = layout(source), layout(target)
    require(a.keys() == b.keys(), 'ELF section set changed')
    copies, fills = [], []
    padding = bytearray(target)
    for name, (dst, size) in b.items():
        src, length = a[name]
        before = source[src:src+length]
        after = target[dst:dst+size]
        padding[dst:dst+size] = bytes(size)
        if name == '.dynstr':
            require(after.startswith(before) and after[length:] in (b'$ORIGIN\0', b'$ORIGIN/../lib\0'), name)
        elif name == '.interp':
            require(re.fullmatch(rb'/usr/lib/e5-(radio|modem)/e5-modem-compat/lib/ld-musl-aarch64\.so\.1\x00', after), name)
        elif name not in ('ELF','PH','SH','.dynamic','.dynsym'):
            require(before == after, 'unexpected ELF change in '+name)
        copies.append((dst,src,min(length,size)))
        if before != after:
            for i, value in enumerate(after):
                if value != (before[i] if i < length else 0):
                    if name == '.dynsym':
                        require(i%24 in (6,7), 'unexpected symbol edit')
                    fills.append((dst+i,1,value))
    # patchelf leaves runs of X or Z in otherwise zero-filled alignment gaps.
    for match in re.finditer(b'X+|Z+', padding):
        fills.append((match.start(),len(match[0]),match[0][0]))
    require(not set(padding)-{0,88,90}, 'unexpected ELF padding')
    return dict(copies=copies, fills=fills)


class Factory:
    def __init__(self, pseudo, work):
        path = Path(os.environ['SC_E5_STOCK_ROM'])
        require(sha(path.read_bytes()) == ROM, 'wrong E5 stock SquashFS')
        header, data = pseudo(path, work)
        self.files = {}
        self.by_hash = {}
        for line in header.decode().splitlines():
            if ' R ' in line:
                name, attrs = line.rsplit(' R ',1)
                size, start = map(int,attrs.split()[4:6])
                raw = data[start:start+size]
                self.files[name] = raw
                self.by_hash[sha(raw)] = name
        driver = self.files[DRIVER]
        require(sha(driver) == '0ce56c054f290c355b1f8f4ec8f7f9a30bfc4e6ac32ea2991a5b23c54200d06c', DRIVER)
        self.wifi = {}
        for key, (start,size,pin) in WIFI.items():
            blob = driver[start:start+size]
            require(sha(blob) == pin, key)
            if key != 'rom_patch':
                require(zlib.crc32(blob[:-4]) == int.from_bytes(blob[-4:],'little'), key+' firmware CRC')
            self.wifi['lib/firmware/mediatek/mt7915_'+key+'.bin'] = blob
        self.aliases = {}

    def customize(self, header, data):
        # Keep apk's original package record. These are local firmware overrides.
        out = bytearray()
        lines = []
        changed = set()
        for line in header.decode().splitlines(keepends=True):
            if ' R ' in line:
                fields = line.split()
                name = fields[0]
                size,start = map(int,fields[6:8])
                raw = data[start:start+size]
                if name.endswith('/e5-modem-compat/MANIFEST.json'):
                    for f in json.loads(raw)['files'].values():
                        self.aliases[f['sha256']] = f.get('stock_sha256', f['sha256'])
                if name in self.wifi:
                    new = self.wifi[name]
                    if name.endswith(('_wa.bin','_wm.bin')):
                        require(new[-36:-29] == raw[-36:-29], 'Wi-Fi trailer format changed')
                    raw = new
                    changed.add(name)
                fields[6:8] = [str(len(raw)),str(len(out))]
                out.extend(raw)
                line = ' '.join(fields)+'\n'
            lines.append(line)
        require(changed == self.wifi.keys(), 'incomplete Wi-Fi inventory')
        return ''.join(lines).encode(), bytes(out)

    def sources(self, inputs, wired=False):
        result, indices = [], {}
        relocated = 0
        for entry in inputs:
            key = entry['sha']
            name = entry['paths'][0]
            if name in self.wifi:
                path = DRIVER
                start,size,_ = next(v for v in WIFI.values() if v[2] == key)
                entry['copies'] = [(0,start,size)]
            elif key in self.aliases and self.aliases[key] != key:
                path = self.by_hash[self.aliases[key]]
                require(path.startswith(('usr/bin/','usr/lib/','lib/')), path)
                entry.update(relocation(self.files[path],entry['data']))
                relocated += 1
            else:
                path = next(p for p in entry['paths'] if p in self.files and sha(self.files[p]) == key)
            if path not in indices:
                indices[path] = len(result)
                raw = self.files[path]
                result.append(dict(sha=sha(raw),size=len(raw),paths=[path],data=raw))
            entry['source'] = indices[path]
        require((relocated,len(result),len(inputs)) == ((34,352,354) if wired else (36,354,356)), 'unexpected factory input set')
        return result
