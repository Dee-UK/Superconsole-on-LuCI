#!/usr/bin/env python3
"""Exercise the T830 runtime supervisor functions and the adapters' namespace guard.

Sources the shipped supervise (T830_SUPERVISE_LIB=1) and island.sh in a disposable
directory. Fake roots, partition images and a recording start_daemon replace the
vendor daemons; no chroot, mount, namespace, device node or root permission is used.
"""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FILES = ROOT / 'distribution/openwrt/feed/modem-runtime/modem-runtime-t830/files'
BOARD = ROOT / 'product/superconsole/packages/feed/superconsole-device-er701/files/usr/share/modem-runtime'
SUP = FILES / 'usr/libexec/modem-t830/supervise'
ISL = FILES / 'usr/libexec/modem-t830/island.sh'
failures = []


def check(ok, name, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name)
    if not ok:
        failures.append(name)
        if detail:
            print('     ' + str(detail).strip().replace('\n', '\n     '))


def sh(script, d, env=None):
    e = dict(os.environ, T830_SUPERVISE_LIB='1', T830_CONF=str(d / 'conf'), T830_RT=str(d / 'rt'))
    e.update(env or {})
    return subprocess.run(['sh', '-c', script], capture_output=True, text=True, env=e, timeout=60)


def setup(d, nv=('raw', 'proinfo_raw'), link=False, mdinit=True):
    real = d / 'island' / 'root'
    (real / 'usr/bin').mkdir(parents=True)
    (real / 'mnt/vendor/nvram').mkdir(parents=True)
    if mdinit:
        f = real / 'usr/bin/ccci_mdinit'
        f.write_text('#!/bin/sh\n')
        f.chmod(0o755)
    for n in nv:
        (real / 'mnt/vendor/nvram' / n).write_bytes(b'nv')
    root = real
    if link:
        (d / 'linked').symlink_to(d / 'island')
        root = d / 'linked' / 'root'
    (d / 'rt').mkdir()
    (d / 'part').write_bytes(os.urandom(4096))
    (d / 'conf').write_text(
        f'T830_ROOT={root}\nT830_FIRMWARE_PART=md1img_b\n'
        f'T830_FIRMWARE_CACHE={d}/island/firmware/md1img-b.bin\n'
        'T830_NV="nvram:raw proinfo:proinfo_raw"\nT830_WORKERS=/nonexistent\n')
    return real


LIB = f'. "{SUP}"; logger() {{ :; }}; '

# Declared root.
with tempfile.TemporaryDirectory() as t:
    d = Path(t).resolve(); setup(d)
    r = sh(LIB + 'declared && echo yes', d)
    check(r.stdout.strip() == 'yes', 'declared: real root with the vendor init daemon is accepted', r.stderr)
with tempfile.TemporaryDirectory() as t:
    d = Path(t).resolve(); setup(d, link=True)
    r = sh(LIB + 'declared && echo yes || echo no', d)
    check(r.stdout.strip() == 'no', 'declared: a root reached through a link is refused', r.stdout + r.stderr)
with tempfile.TemporaryDirectory() as t:
    d = Path(t).resolve(); setup(d, mdinit=False)
    r = sh(LIB + 'declared && echo yes || echo no', d)
    check(r.stdout.strip() == 'no', 'declared: a root without the vendor daemons is refused', r.stdout)
with tempfile.TemporaryDirectory() as t:
    d = Path(t).resolve(); setup(d)
    r = sh(f'rm "{d}/conf"; ' + LIB + 'declared && echo yes || echo no', d)
    check(r.stdout.strip() == 'no', 'declared: no declaration, no fallback location', r.stdout)

# Private NV copies.
with tempfile.TemporaryDirectory() as t:
    d = Path(t).resolve(); setup(d)
    r = sh(LIB + 'declared; nv_missing && echo missing || echo complete', d)
    check(r.stdout.strip() == 'complete', 'nv: both private copies present', r.stdout)
with tempfile.TemporaryDirectory() as t:
    d = Path(t).resolve(); setup(d, nv=('raw',))
    r = sh(LIB + 'declared; nv_missing', d)
    check(r.stdout.strip() == 'proinfo_raw', 'nv: an absent private copy is named (start refused)', r.stdout)

# Firmware cache against the current partition.
with tempfile.TemporaryDirectory() as t:
    d = Path(t).resolve(); real = setup(d); fw = d / 'island/firmware/md1img-b.bin'
    r = sh(LIB + f'declared; firmware_cache "{d}/part" && echo ok', d)
    check(r.stdout.strip().endswith('ok') and fw.read_bytes() == (d / 'part').read_bytes() and (fw.stat().st_mode & 0o777) == 0o400,
          'cache: missing copy is made from the partition, read-only', r.stdout + r.stderr)
    m = fw.stat().st_mtime_ns
    r = sh(LIB + f'declared; firmware_cache "{d}/part" && echo ok', d)
    check(r.stdout.strip() == 'ok' and fw.stat().st_mtime_ns == m, 'cache: matching copy is used unchanged', r.stdout)
    (d / 'part').write_bytes(os.urandom(4096))
    r = sh(LIB + f'declared; firmware_cache "{d}/part" && echo ok', d)
    check(r.stdout.strip().endswith('ok') and fw.read_bytes() == (d / 'part').read_bytes(),
          'cache: copy differing from the current partition is replaced', r.stdout + r.stderr)

# nvram_daemon success condition.
def nv_case(body, nvwait=3):
    with tempfile.TemporaryDirectory() as t:
        d = Path(t).resolve(); real = setup(d); (real / 'tmp').mkdir()
        fake = d / 'nvd'
        fake.write_text('#!/bin/sh\n' + body.replace('ROOT', str(real)) + '\n')
        fake.chmod(0o755)
        r = sh(LIB + f'declared; NV_WAIT={nvwait}; start_daemon() {{ "{fake}" & echo $! > "$RT/$1.pid"; }}; '
               'nv_prepare && echo started || echo refused; cat "$RT/nvram_daemon.exit" 2>/dev/null; cat "$RT/state" 2>/dev/null', d)
        return r.stdout.split('\n')


out = nv_case(': > ROOT/tmp/nvram_init; exit 0')
check(out[0] == 'started' and out[1] == '0', 'nvram: marker written and one-shot exit 0 -> start continues', out)
out = nv_case(': > ROOT/tmp/nvram_init; exit 3')
check(out[0] == 'started' and out[1] == '3', 'nvram: nonzero exit with marker is recorded, not gated (status unverified)', out)
out = nv_case('exit 0')
check(out[0] == 'refused' and 'without tmp/nvram_init' in ' '.join(out), 'nvram: exit without the marker refuses the start', out)
out = nv_case('sleep 20', nvwait=2)
check(out[0] == 'refused' and 'still running' in ' '.join(out), 'nvram: still running after the wait refuses the start', out)

# Declared device view (reads the real /dev; creates no node and mounts nothing).
def dev_case(names, src='/dev'):
    with tempfile.TemporaryDirectory() as t:
        d = Path(t).resolve(); setup(d)
        (d / 'plain').write_text('x')
        r = sh(LIB + f'cd "{d}"; dev_resolve "{names}"', d, env={'T830_DEVSRC': src})
        return r.stdout.split()


check(dev_case('null zero') == ['null', 'zero'], 'dev: declared host character nodes resolve', dev_case('null zero'))
check(dev_case('nul*') == ['null'], 'dev: a declared pattern resolves against /dev only', dev_case('nul*'))
check(dev_case('null sc-no-such-node') == ['null', 'missing:sc-no-such-node'], 'dev: an absent declared node is named, not skipped')
check(dev_case('sc-no-such*') == ['missing:sc-no-such*'], 'dev: a pattern matching nothing is named unexpanded')
check(dev_case('../dev/null block/x') == ['missing:../dev/null', 'missing:block/x'], 'dev: names outside /dev are refused')
with tempfile.TemporaryDirectory() as t:
    src = Path(t); (src / 'notchar').write_text('x')
    check(dev_case('notchar', src=str(src)) == ['missing:notchar'], 'dev: a non-character file is not a device node')
with tempfile.TemporaryDirectory() as t:
    d = Path(t).resolve(); setup(d)
    r = sh(LIB + 'declared; T830_DEV=; prepare; echo "rc=$? $PREP_FAULT"', d)
    check('rc=1 no declared device view' in r.stdout, 'prepare: no declared device view refuses before any mount', r.stdout + r.stderr)
check('mount --bind /dev ' not in SUP.read_text(), 'supervise: the host /dev is never bound whole')

# Adapter namespace guard.
def isl_case(prep):
    with tempfile.TemporaryDirectory() as t:
        d = Path(t).resolve(); setup(d)
        r = sh(f'{prep}; . "{ISL}"; island_ready && echo ok || echo refused', d)
        return r.stdout.strip(), r.stderr


o, e = isl_case(':')
check(o == 'refused' and 'not ready' in e, 'island: refuses before READY', o + e)
o, e = isl_case(': > "$T830_RT/ready"; echo 1 > "$T830_RT/supervisor.pid"; echo "mnt:[1]" > "$T830_RT/mntns"')
check(o == 'refused' and 'namespace' in e, 'island: refuses when the recorded namespace is not the live supervisor\'s', o + e)
o, e = isl_case(': > "$T830_RT/ready"; echo $$ > "$T830_RT/supervisor.pid"; readlink /proc/$$/ns/mnt > "$T830_RT/mntns"')
check(o == 'ok', 'island: accepts the live supervisor namespace', o + e)

# Adapter argument checks (exit before any modem access).
reader = ISL.with_name('radio-read').read_text().replace('. /usr/libexec/modem-t830/island.sh', f'. "{ISL}"')
r = subprocess.run(['sh', '-c', reader, 'radio-read', 'bogus'], capture_output=True, text=True,
                   env=dict(os.environ, T830_CONF='/dev/null', T830_RT='/nonexistent'))
check(r.returncode == 2, 'radio-read: unknown query refused', r.stderr)

# Every read name the mediatek-t830 provider asks for is accepted by this adapter and served by
# the owned AT worker (get_exploration stops at the first refused read, emptying the report).
prov = (ROOT / 'product/superconsole/radio/engine/providers/t830/provider.go').read_text()
asked = set(re.findall(r'"AT\+EDMFAPP=[0-9,]+"\s*:\s*"([a-z_]+)"', prov)) - {'carriers'}
check(len(asked) >= 13, 'provider exploration read names found', str(sorted(asked)))
worker = (ROOT / 'distribution/openwrt/feed/modem-runtime/superconsole-t830-helpers/src/radio/at-worker.c').read_text()
served = set(re.findall(r'"([a-z_]+)"', re.search(r'names\[\] = \{([^}]*)\}', worker).group(1)))
for name in sorted(asked):
    r = subprocess.run(['sh', '-c', reader, 'radio-read', name], capture_output=True, text=True,
                       env=dict(os.environ, T830_CONF='/dev/null', T830_RT='/nonexistent'))
    check('unknown query' not in r.stderr and r.returncode != 2, f'radio-read: provider read {name} accepted', r.stderr)
    check(name in served, f'at-worker: provider read {name} served', '')

for f in ('supervise', 'radio-read', 'session', 'island.sh'):
    r = subprocess.run(['sh', '-n', str(FILES / 'usr/libexec/modem-t830' / f)], capture_output=True, text=True)
    check(r.returncode == 0, f'syntax: {f}', r.stderr)
check(not (FILES / 'usr/share/modem-runtime/t830-runtime.conf').exists(), 'family runtime package carries no board declaration')
conf = (BOARD / 't830-runtime.conf').read_text()
check('T830_DEV="ccci_*"' in conf and 'ccci_ccb_ctrl' in conf and 'T830_DEV_READY=' in conf, 'ER701 device package declares its device view')
check('T830_ROOT=/opt/sc-t830/root' in conf and 'T830_FIRMWARE_PART=md1img_b' in conf, 'ER701 device package declares its root and partition')
import json
check(json.loads((BOARD / 't830-radio.json').read_text())['library'].startswith('/opt/sc-t830/root/'), 'ER701 reader declaration names the declared root')
r = subprocess.run(['sh', '-c', f'. "{ISL}"; island_ready || echo refused'], capture_output=True, text=True,
                   env=dict(os.environ, T830_CONF='/nonexistent', T830_RT='/nonexistent'))
check('refused' in r.stdout and 'declaration' in r.stderr, 'island: no board declaration, adapters unavailable', r.stdout + r.stderr)
print(f'{len(failures)} failure(s)')
sys.exit(1 if failures else 0)
