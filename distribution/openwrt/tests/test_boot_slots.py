#!/usr/bin/env python3
"""boot-fallback slots: reports the next boot slot and switches only between the board's
two declared control blocks, touching no other byte and refusing unknown states."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SLOTS = ROOT / 'distribution/openwrt/feed/system/boot-fallback/files/usr/libexec/boot-fallback/slots'
CONF = ROOT / 'devices/er701/base-files/lib/boot-fallback/tplink,er701-5g-outdoor.conf'
P = dict(l.split('=', 1) for l in CONF.read_text().splitlines() if l.startswith('BF_'))
REST, TRY, SPENT = (bytes.fromhex(P[k]) for k in ('BF_RECOVERY', 'BF_PRODUCT_ATTEMPT', 'BF_PRODUCT_SPENT'))
failures = []


def check(ok, name, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name)
    if not ok:
        failures.append((name, detail))


def misc(block):
    raw = bytearray(os.urandom(64 * 1024))
    raw[2048:2048 + len(block)] = block
    return bytes(raw)


def run(part, *args, cmdline='console=x bootslot=a', conf=CONF, restart='0', chosen=False):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        if chosen:
            (d / 'chosen').write_text('')
        (d / 'parts').mkdir()
        if part is not None:
            (d / 'parts/misc').write_bytes(part)
        (d / 'bin').mkdir()
        (d / 'bin/hexdump').write_text("#!/bin/sh\nod -An -v -tx1 | tr -d ' \\n'\n")
        (d / 'bin/logger').write_text('#!/bin/sh\nexit 0\n')
        for f in ('hexdump', 'logger'):
            (d / 'bin' / f).chmod(0o755)
        env = dict(os.environ, PATH=str(d / 'bin') + ':' + os.environ['PATH'], BOOT_FALLBACK_CONF=str(conf),
                   BOOT_FALLBACK_PART_DIR=str(d / 'parts'), BOOT_FALLBACK_CMDLINE=cmdline,
                   BOOT_FALLBACK_CHOSEN=str(d / 'chosen'))
        if restart is not None:
            env['BOOT_FALLBACK_PRODUCT_RESTART'] = restart
        r = subprocess.run(['sh', str(SLOTS), *args], capture_output=True, text=True, env=env)
        after = (d / 'parts/misc').read_bytes() if (d / 'parts/misc').exists() else None
        try:
            out = json.loads(r.stdout)
        except ValueError:
            out = {'raw': r.stdout, 'stderr': r.stderr}
        return after, out, r.returncode


check(len(TRY) == len(REST) == 32 and TRY[4:8] == b'BCAB', 'ER701 product attempt is a 32-byte BCAB block')
_, out, rc = run(None, 'capabilities')
check(rc == 0 and out == {'features': {'bootSlots': {'state': 'supported', 'slots': ['a', 'b']}}}, 'capability declared', out)
with tempfile.TemporaryDirectory() as d:
    _, out, rc = run(None, 'capabilities', conf=Path(d) / 'absent.conf')
    check(rc == 0 and out == {'features': {}}, 'undeclared board: no capability', out)
rest = misc(REST)
after, out, rc = run(rest, 'status')
check(rc == 0 and out['current'] == 'a' and out['next'] == 'a' and after == rest, 'resting block: next boot slot A', out)
after, out, rc = run(rest, 'next', 'b')
check(rc == 0 and out['next'] == 'b' and after == misc(TRY)[:0] + after and after[2048:2080] == TRY, 'next b writes the product attempt', out)
check(after[:2048] == rest[:2048] and after[2080:] == rest[2080:], 'no byte outside the block changes')
after2, out, rc = run(after, 'next', 'a', cmdline='bootslot=b')
check(rc == 0 and out['current'] == 'b' and out['next'] == 'a' and after2 == rest, 'next a restores the resting block exactly', out)
after, out, rc = run(rest, 'next', 'a')
check(rc == 0 and after == rest, 'already selected: nothing written', out)
odd = bytearray(REST); odd[14] = 0x3f; odd = misc(bytes(odd))
after, out, rc = run(odd, 'status')
check(rc == 0 and out['next'] == 'unknown', 'unknown block reported as unknown', out)
after, out, rc = run(odd, 'next', 'b')
check(rc != 0 and after == odd, 'unknown block: nothing written', out)
after, out, rc = run(rest, 'next', 'c')
check(rc != 0 and after == rest, 'invalid slot refused', out)
after, out, rc = run(None, 'status')
check(rc != 0 and 'error' in out, 'missing partition refused', out)
spent = misc(SPENT)
after, out, rc = run(spent, 'status', cmdline='bootslot=b')
check(rc == 0 and out['current'] == 'b' and out['next'] == 'a' and after == spent, 'spent attempt (observed on slot B): next boot slot A', out)
after, out, rc = run(spent, 'next', 'a', cmdline='bootslot=b')
check(rc == 0 and after[2048:2080] == REST and after[:2048] == spent[:2048] and after[2080:] == spent[2080:], 'next a from spent writes the resting block exactly', out)
after, out, rc = run(spent, 'next', 'b', cmdline='bootslot=b')
check(rc == 0 and out['next'] == 'b' and after[2048:2080] == TRY, 'next b from spent writes a fresh attempt', out)
check(sum(a != b for a, b in zip(SPENT, TRY)) == 1, 'spent differs from the attempt only in its try count')

# Ordinary restart stays on the product slot (product_restart on).
after, out, rc = run(spent, 'status', cmdline='bootslot=b', restart='1')
check(rc == 0 and out['next'] == 'b' and out['power_loss'] == 'a' and out['product_once'] is False and after == spent,
      'restart on: status shows next b, power loss a', out)
after, out, rc = run(spent, 'restart', cmdline='bootslot=b', restart='1')
check(rc == 0 and after[2048:2080] == TRY and after[:2048] == spent[:2048] and after[2080:] == spent[2080:],
      'restart hook from the spent block writes only the product attempt', out)
after, out, rc = run(rest, 'restart', cmdline='bootslot=b', restart='1')
check(rc == 0 and after[2048:2080] == TRY, 'restart hook from the resting block writes the product attempt', out)
attempt = misc(TRY)
after, out, rc = run(attempt, 'restart', cmdline='bootslot=b', restart='1')
check(rc == 0 and after == attempt, 'restart hook: attempt already set, nothing written', out)
after, out, rc = run(spent, 'restart', cmdline='bootslot=b', restart='1', chosen=True)
check(rc == 0 and after == spent and out['next'] == 'a', 'restart hook respects a slot chosen for this restart', out)
after, out, rc = run(rest, 'restart', cmdline='bootslot=a', restart='1')
check(rc == 0 and after == rest, 'restart hook does nothing on the recovery slot', out)
after, out, rc = run(spent, 'restart', cmdline='bootslot=b', restart='0')
check(rc == 0 and after == spent, 'restart hook off: nothing written', out)
after, out, rc = run(odd, 'restart', cmdline='bootslot=b', restart='1')
check(rc == 0 and after == odd, 'restart hook leaves an unknown block alone', out)
after, out, rc = run(spent, 'restart', cmdline='bootslot=b', restart=None)
check(rc == 0 and after[2048:2080] == TRY, 'restart hook is on when the option is unset', out)
with tempfile.TemporaryDirectory() as temp:
    d = Path(temp)
    conf, selector, boot = d/'board.conf', d/'next_slot', d/'boot_b'
    boot.write_bytes(b'stock fixture')
    pin = hashlib.sha256(boot.read_bytes()).hexdigest()
    conf.write_text(f"BF_PRODUCT_SLOT=a\nBF_SELECTOR='{selector}'\nBF_RECOVERY_BOOT='{boot}'\n")
    _, out, rc = run(None, 'capabilities', conf=conf)
    check(rc == 0 and out == {'features': {}}, 'no selector or recovery pin, no capability')
    selector.write_text('a\n')
    _, out, rc = run(None, 'next', 'b', conf=conf)
    check(rc != 0 and selector.read_text() == 'a\n', 'unqualified recovery refused')
    conf.write_text(conf.read_text() + f"BF_RECOVERY_SHA256={pin}\n")
    _, out, rc = run(None, 'next', 'b', conf=conf)
    check(rc == 0 and out['current'] == out['product'] == 'a' and
          out['next'] == out['power_loss'] == out['recovery'] == 'b' and
          out['product_once'] is False and selector.read_text() == 'b\n', 'persistent selector readback', out)
    run(None, 'restart', conf=conf, restart='1')
    check(selector.read_text() == 'b\n', 'no automatic attempt on a persistent selector')
    _, out, rc = run(None, 'next', 'a', conf=conf)
    check(rc == 0 and out['next'] == 'a' and selector.read_text() == 'a\n', 'cancel before reboot')
    for line in ('bootslot=b', 'bootslot=a bootslot=a', 'no-slot'):
        _, out, rc = run(None, 'next', 'b', conf=conf, cmdline=line)
        check(rc != 0 and selector.read_text() == 'a\n', 'refuse unexpected boot identity ' + line)
    boot.write_bytes(b'modified')
    _, out, rc = run(None, 'next', 'b', conf=conf)
    check(rc != 0 and selector.read_text() == 'a\n', 'recovery digest mismatch leaves choice unchanged')
print('%d failure(s)' % len(failures))
sys.exit(1 if failures else 0)
