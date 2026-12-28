#!/usr/bin/env python3
"""Inspect preserved MediaTek LK root metadata; never grant firmware admission.

The five DT properties carry a native RSA public-key view, a split DER TBS and
its RSA-PSS signature. This checks their internal consistency without a private
key. A self-consistent signature does not authenticate its key or a root image.
"""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile

PROPERTIES = ('pubk', 'predata', 'hashvallist', 'postdata', 'sigval')
RSA = bytes.fromhex('2a864886f70d010101')
IMAGE_HASH = bytes.fromhex('60867693160206')
IMAGE_SIZE = bytes.fromhex('60867693160208')


def tlv(raw, at):
    if at < 0 or at + 2 > len(raw):
        raise ValueError('truncated DER header')
    tag, length, start = raw[at], raw[at + 1], at + 2
    if length & 128:
        count = length & 127
        if not 1 <= count <= 4 or start + count > len(raw) or raw[start] == 0:
            raise ValueError('invalid DER length')
        length = int.from_bytes(raw[start:start + count], 'big')
        start += count
        if length < 128:
            raise ValueError('nonminimal DER length')
    end = start + length
    if end > len(raw):
        raise ValueError('truncated DER value')
    return tag, at, start, end


def children(raw, field):
    at, end = field[2:]
    result = []
    while at < end:
        item = tlv(raw, at)
        if item[3] > end:
            raise ValueError('DER child crosses parent')
        result.append(item)
        at = item[3]
    return result


def integer(raw, item):
    value = raw[item[2]:item[3]]
    if (item[0] != 2 or not value or value[0] & 128
            or len(value) > 1 and value[0] == 0 and not value[1] & 128):
        raise ValueError('invalid positive DER integer')
    return int.from_bytes(value, 'big')


def inspect(props):
    values = {}
    for name in PROPERTIES:
        value = props.get('rootfs,' + name)
        if not isinstance(value, bytes) or not value or len(value) > 16384:
            raise ValueError('missing or invalid rootfs,' + name)
        values[name] = value
    pre, hashes, post = [values[n] for n in ('predata', 'hashvallist', 'postdata')]
    tbs = pre + hashes + post
    outer = tlv(tbs, 0)
    if outer[0] != 48 or outer[3] != len(tbs):
        raise ValueError('TBS is not one complete DER sequence')
    fields = children(tbs, outer)
    custom = {}
    spkis = []
    for i, item in enumerate(fields):
        if item[0] == 6:
            oid = tbs[item[2]:item[3]]
            if oid in custom or i + 1 == len(fields):
                raise ValueError('duplicate or incomplete custom field')
            custom[oid] = fields[i + 1]
        if item[0] == 48:
            parts = children(tbs, item)
            if len(parts) == 2 and parts[0][0] == 48 and parts[1][0] == 3:
                algorithm = children(tbs, parts[0])
                if algorithm and algorithm[0][0] == 6 and tbs[algorithm[0][2]:algorithm[0][3]] == RSA:
                    spkis.append((item, parts[1]))
    if IMAGE_HASH not in custom or IMAGE_SIZE not in custom or len(spkis) != 1:
        raise ValueError('image hash, size or RSA public key absent/ambiguous')
    digest = custom[IMAGE_HASH]
    if (digest[0] != 3 or digest[2] == digest[3] or tbs[digest[2]] != 0
            or digest[2] + 1 != len(pre) or digest[3] != len(pre) + len(hashes)):
        raise ValueError('DT hash split does not match the image-hash BIT STRING')
    size = integer(tbs, custom[IMAGE_SIZE])
    spki, key = spkis[0]
    if key[2] == key[3] or tbs[key[2]] != 0:
        raise ValueError('RSA BIT STRING has unused bits')
    rsa = tbs[key[2] + 1:key[3]]
    sequence = tlv(rsa, 0)
    if sequence[0] != 48 or sequence[3] != len(rsa):
        raise ValueError('invalid RSA public-key sequence')
    numbers = children(rsa, sequence)
    if len(numbers) != 2:
        raise ValueError('invalid RSA public-key fields')
    modulus, exponent = [integer(rsa, x) for x in numbers]
    native = values['pubk']
    if len(native) != 520 or len(values['sigval']) != 256:
        raise ValueError('unsupported native RSA key/signature size')
    nsize, esize = struct.unpack_from('<I', native, 256)[0], struct.unpack_from('<I', native, 516)[0]
    if (nsize != 256 or not 1 <= esize <= 256 or modulus.bit_length() != 2048
            or exponent < 3 or exponent % 2 == 0
            or int.from_bytes(native[:256], 'big') != modulus
            or int.from_bytes(native[260:260 + esize], 'big') != exponent
            or any(native[260 + esize:516])):
        raise ValueError('native public key disagrees with the signed TBS key')
    with tempfile.TemporaryDirectory(prefix='sc-lk-root-inspect-') as directory:
        work = Path(directory)
        (work/'key.der').write_bytes(tbs[spki[1]:spki[3]])
        (work/'tbs').write_bytes(tbs)
        (work/'sig').write_bytes(values['sigval'])
        public = subprocess.run(['openssl', 'pkey', '-pubin', '-inform', 'DER', '-in', str(work/'key.der'),
                                 '-pubout'], capture_output=True, check=True).stdout
        (work/'key.pem').write_bytes(public)
        verified = subprocess.run(['openssl', 'dgst', '-sha256', '-verify', str(work/'key.pem'),
                                   '-sigopt', 'rsa_padding_mode:pss', '-sigopt', 'rsa_pss_saltlen:32',
                                   '-signature', str(work/'sig'), str(work/'tbs')], capture_output=True)
        if verified.returncode:
            raise ValueError('root metadata RSA-PSS signature does not verify')
    placeholder = hashes == b'\0' and size == 0
    consistent = size > 0 and len(hashes) == 32 * ((size + 128 * 1024 * 1024 - 1) // (128 * 1024 * 1024))
    return {'version': 1, 'signature-valid': True, 'native-public-key-matches-TBS': True,
            'signed-image-size': size, 'signed-hash-bytes': len(hashes),
            'signed-hash-placeholder': placeholder, 'chunk-hash-shape-consistent': consistent,
            'TBS-sha256': hashlib.sha256(tbs).hexdigest(),
            'properties': {n: {'bytes': len(v), 'sha256': hashlib.sha256(v).hexdigest()} for n, v in values.items()},
            'trust-anchor-authenticated': False, 'root-payload-verified': False,
            'installed-policy-verified': False, 'firmware-admitted': False, 'hardware-accessed': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dtb', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('output already exists; preserve prior evidence')
    properties = runpy.run_path(str(Path(__file__).with_name('fdt.py')))['properties']
    raw = args.dtb.read_bytes()
    report = inspect(properties(raw).get('/chosen', {}))
    report['input-DTB-sha256'] = hashlib.sha256(raw).hexdigest()
    args.out.write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
