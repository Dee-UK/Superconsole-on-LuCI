#!/usr/bin/env python3
"""android_bootimg_v2.py: deterministic packing and parse/reproduce round trip. With
SC_PRIVATE_BOOT_REFERENCE set to a signed reference boot image, also checks that its
unsigned prefix is reproduced byte for byte (the private file is never committed)."""
import gzip
import importlib.util
import os
import struct
import runpy
from pathlib import Path

H = Path(__file__).resolve().parent
s = importlib.util.spec_from_file_location('b', H.parent / 'targets/common/android_bootimg_v2.py')
b = importlib.util.module_from_spec(s)
s.loader.exec_module(b)
ARGS = ('mt6890', 'bootopt=64S3,32N2,64N2', 0x40000000, 0x80000, 0x1000000, 0xf00000, 0x2f00000,
        0x1f00000, 0x20000, 2048)
k = gzip.compress(os.urandom(5000), mtime=0)
dt = bytes.fromhex('d7b7ab1e') + os.urandom(3000)
img = b.pack(k, dt, *ARGS)
assert img == b.pack(k, dt, *ARGS), 'not deterministic'
assert len(img) % 2048 == 0 and img[:8] == b'ANDROID!'
assert struct.unpack_from('<I', img, 8)[0] == len(k)
assert struct.unpack_from('<IQ', img, 1648) == (len(dt), 0x41f00000)
ok, p, out = b.reproduce(img + b'cert1-trailer-placeholder')
assert ok and p['kernel'] == k and p['dtb'] == dt and p['cmdline'] == 'bootopt=64S3,32N2,64N2'
# The legacy signer entry point delegates to the same common geometry.
signer = runpy.run_path(str(H.parent / 'targets/mt6890/sign-lk-boot.py'))
for ramdisk, second in [(b'', b''), (b'ramdisk', b''), (b'ramdisk', b'second')]:
    image = b.pack(k, dt, *ARGS, ramdisk=ramdisk, second=second)
    assert signer['layout'](image) == (len(image), 2048)
    assert b.reproduce(image)[0]
for offset, value in [(36, 0), (40, 1), (1632, 1)]:
    invalid = bytearray(img)
    struct.pack_into('<I', invalid, offset, value)
    try:
        signer['layout'](invalid)
    except ValueError:
        pass
    else:
        raise AssertionError('invalid geometry accepted')
n = 10
ref = os.environ.get('SC_PRIVATE_BOOT_REFERENCE')
if ref:
    ok, p, out = b.reproduce(Path(ref).read_bytes())
    assert ok, 'private reference not reproduced'
    n += 1
print(f'{n} boot image checks passed')
