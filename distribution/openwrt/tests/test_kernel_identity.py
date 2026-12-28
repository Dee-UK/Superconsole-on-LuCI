#!/usr/bin/env python3
"""kernel-identity preinit hook: records match / mismatch / unavailable for the running
kernel's standard notes against the admitted cohort's, and logs anything but a match.
SC_KERNEL_IDENTITY_TREE=<extracted rootfs> runs it against the installed hook and expected
hash; --notes FILE supplies the cohort kernel.notes (default: a generated fixture)."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TREE = os.environ.get('SC_KERNEL_IDENTITY_TREE')
HOOK = Path(TREE or ROOT / 'distribution/openwrt/feed/system/kernel-identity/files') / 'lib/preinit/05_kernel_identity'
arg = lambda k: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else None
notes = Path(arg('--notes')).read_bytes() if arg('--notes') else b'\x04\x00\x00\x00\x14\x00\x00\x00\x03\x00\x00\x00GNU\x00' + os.urandom(20)
expected = (Path(TREE) / 'lib/kernel-identity/notes.sha256').read_text().strip() if TREE else hashlib.sha256(notes).hexdigest()
passed = []


def run(running, want=expected):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        if running is not None:
            (d / 'notes').write_bytes(running)
        (d / 'want').write_text(want + '\n' if want else '')
        env = dict(os.environ, KERNEL_IDENTITY_NOTES=str(d / 'notes'), KERNEL_IDENTITY_STATUS=str(d / 'st.json'),
                   KERNEL_IDENTITY_EXPECTED=str(d / 'want'), KERNEL_IDENTITY_KMSG=str(d / 'kmsg'))
        script = 'boot_hook_add() { :; }\n. "$1"\nkernel_identity_check\n'
        subprocess.run(['sh', '-c', script, 'sh', str(HOOK)], check=True, env=env)
        kmsg = (d / 'kmsg').read_text() if (d / 'kmsg').exists() else ''
        return json.loads((d / 'st.json').read_text()), kmsg


def check(cond, name, detail=''):
    if not cond:
        sys.exit(f'FAIL {name}: {detail}')
    passed.append(name)


check(expected == hashlib.sha256(notes).hexdigest(), 'installed expectation equals the cohort kernel notes', expected)
st, k = run(notes)
check(st['state'] == 'match' and not k, 'matching notes recorded, nothing logged', (st, k))
st, k = run(notes[:-1] + bytes([notes[-1] ^ 1]))
check(st['state'] == 'mismatch' and 'ERROR' in k, 'different kernel reported as mismatch', (st, k))
st, k = run(None)
check(st['state'] == 'unavailable' and 'ERROR' in k, 'missing /sys/kernel/notes reported', (st, k))
st, k = run(notes, want='')
check(st['state'] == 'unavailable' and 'ERROR' in k, 'missing expectation reported', (st, k))
if arg('--results'):
    Path(arg('--results')).write_text(json.dumps({'tree': TREE, 'passed': passed}, indent=1) + '\n')
print(f'{len(passed)} kernel identity checks passed')
