#!/usr/bin/env python3
"""boot-fallback anchor: restores exactly the declared recovery selection, only on the
product slot, only when armed, touches no other byte, and records every outcome."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ANCHOR = ROOT / 'distribution/openwrt/feed/system/boot-fallback/files/usr/libexec/boot-fallback/anchor'
CONF = ROOT / 'devices/er701/base-files/lib/boot-fallback/tplink,er701-5g-outdoor.conf'
REC = bytes.fromhex(dict(l.split('=', 1) for l in CONF.read_text().splitlines() if l.startswith('BF_'))['BF_RECOVERY'])
failures = []


def check(ok, name, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name)
    if not ok:
        failures.append((name, detail))


def misc(block):
    raw = bytearray(512 * 1024)
    raw[2048:2048 + len(block)] = block
    return bytes(raw)


def run(part, cmdline='console=x bootslot=b', armed='0', conf=CONF):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / 'parts').mkdir()
        if part is not None:
            (d / 'parts/misc').write_bytes(part)
        (d / 'bin').mkdir()
        (d / 'bin/hexdump').write_text("#!/bin/sh\nod -An -v -tx1 | tr -d ' \\n'\n")
        (d / 'bin/hexdump').chmod(0o755)
        env = dict(os.environ, PATH=str(d / 'bin') + ':' + os.environ['PATH'], BOOT_FALLBACK_CONF=str(conf),
                   BOOT_FALLBACK_PART_DIR=str(d / 'parts'), BOOT_FALLBACK_CMDLINE=cmdline,
                   BOOT_FALLBACK_ARMED=armed, BOOT_FALLBACK_STATUS=str(d / 'status.json'))
        r = subprocess.run(['sh', str(ANCHOR)], capture_output=True, text=True, env=env)
        after = (d / 'parts/misc').read_bytes() if (d / 'parts/misc').exists() else None
        st = json.loads((d / 'status.json').read_text()) if (d / 'status.json').exists() else None
        return after, st, r


attempt = bytearray(REC)
attempt[12:16] = bytes([0x0e, 0x02, 0x3f, 0x00])   # synthetic B attempt (higher B priority, tries)
before = misc(bytes(attempt))

check(len(REC) == 32 and REC[4:8] == b'BCAB', 'ER701 recovery selection is the 32-byte BCAB block')
after, st, r = run(misc(REC), armed='1')
check(st['state'] == 'anchored' and after == misc(REC), 'already anchored: nothing written', (st, r.stderr))
after, st, _ = run(before, armed='0')
check(st['state'] == 'differs-disarmed' and after == before, 'disarmed: differs is recorded, nothing written', st)
after, st, r = run(before, armed='1')
check(st['state'] == 'restored' and after == misc(REC), 'armed: exactly the recovery selection restored', (st, r.stderr))
check(after[:2048] == before[:2048] and after[2080:] == before[2080:], 'armed: no byte outside the block changes')
after, st, _ = run(before, cmdline='bootslot=a', armed='1')
check(st['state'] == 'not-product-slot' and after == before, 'slot A boot: nothing written', st)
after, st, _ = run(before, cmdline='bootslot=bb', armed='1')
check(st['state'] == 'not-product-slot' and after == before, 'slot match is exact', st)
after, st, _ = run(None, armed='1')
check(st['state'] == 'unavailable', 'missing partition is recorded', st)
with tempfile.TemporaryDirectory() as d:
    bad = Path(d) / 'bad.conf'
    bad.write_text('BF_PARTITION=misc\nBF_OFFSET=2048\nBF_RECOVERY=zz\nBF_PRODUCT_SLOT=b\n')
    after, st, _ = run(before, armed='1', conf=bad)
    check(st['state'] == 'invalid' and after == before, 'malformed recovery selection refused', st)
    after, st, _ = run(before, armed='1', conf=Path(d) / 'absent.conf')
    check(st['state'] == 'not-declared' and after == before, 'undeclared board: nothing written', st)
print('%d failure(s)' % len(failures))
sys.exit(1 if failures else 0)
