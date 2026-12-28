#!/usr/bin/env python3
"""boot-success consumer (KR-11): milestones, disarmed safety and the armed NVMEM sequence,
against a fixture root (proc, sys, var/run) and a stub ubus. No device, no NAND."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CHECK = ROOT / 'distribution/openwrt/feed/system/boot-success/files/usr/libexec/boot-success/check'
BOARD = ROOT / 'devices/e5-250ma/base-files/lib/boot-success/board.conf'
n = 0


def ok(cond, name, detail=''):
    global n
    if not cond:
        sys.exit(f'FAIL {name}: {detail}')
    n += 1


def fixture(d, overlay=True, identity=True, cooling=True, providers=(('nfi@11005000/boot-control', b'\x01'),),
            compatible='mediatek,lk-ab0-nandx', running=True, watchdog='running'):
    d = Path(d)
    (d / 'proc').mkdir()
    (d / 'proc/uptime').write_text('100.00 50.00\n')
    mounts = ['/dev/root /rom squashfs ro 0 0']
    if overlay:
        mounts += ['/dev/ubi0_1 /overlay ubifs rw 0 0', 'overlayfs:/overlay / overlay rw 0 0']
    (d / 'proc/mounts').write_text('\n'.join(mounts) + '\n')
    (d / 'var/run').mkdir(parents=True)
    if identity:
        (d / 'var/run/unit-identity.json').write_text('{"schema":1,"state":"provisioned","reason":"","ports":{}}\n')
    z = d / 'sys/class/thermal/thermal_zone0'
    z.mkdir(parents=True)
    (z / 'mode').write_text('enabled\n')
    if cooling:
        (z / 'cdev0').mkdir()
        (z / 'cdev0/type').write_text('pwm-fan\n')
    files = []
    for i, (node, value) in enumerate(providers):
        of = d / 'sys/firmware/devicetree/base' / node
        of.mkdir(parents=True, exist_ok=True)
        (of / 'compatible').write_bytes(compatible.encode() + b'\0')
        dev = d / f'sys/bus/nvmem/devices/nvmem{i}'
        dev.mkdir(parents=True)
        (dev / 'of_node').symlink_to(of)
        (dev / 'nvmem').write_bytes(value)
        files.append(dev / 'nvmem')
    ubus = d / 'ubus'
    ubus.write_text('#!/bin/sh\ncase "$3" in list) n=$(echo "$4" | sed \'s/.*"name":"\\([^"]*\\)".*/\\1/\'); '
                    'printf \'{"%s":{"instances":{"i":{"running":%s}}}}\' "$n" ' + ('true' if running else 'false') + ';; '
                    'watchdog) printf \'{"status":"' + watchdog + '"}\';; esac\n')
    ubus.chmod(0o755)
    return d, files


def run(d, armed):
    env = dict(os.environ, BOOT_SUCCESS_ROOT=str(d), BOOT_SUCCESS_STATUS=str(Path(d) / 'status.json'),
               BOOT_SUCCESS_BOARD=str(BOARD), BOOT_SUCCESS_UBUS=str(Path(d) / 'ubus'), BOOT_SUCCESS_WAIT='0',
               BOOT_SUCCESS_ARMED='1' if armed else '0', PATH=str(Path(d)) + ':' + os.environ['PATH'])
    r = subprocess.run(['sh', str(CHECK)], capture_output=True, text=True, env=env)
    return r.returncode, json.loads((Path(d) / 'status.json').read_text())


# jsonfilter is OpenWrt's; the fixture provides a minimal stand-in for the two queries used.
JF = '''#!/usr/bin/env python3
import json,sys
e=sys.argv[sys.argv.index('-e')+1];d=json.load(sys.stdin)
if e=='@.status':print(d.get('status',''))
else:
  for s in d.values():
    for i in s['instances'].values():print('true' if i['running'] else 'false')
'''


def jf(d):
    p = Path(d) / 'jsonfilter'
    p.write_text(JF)
    p.chmod(0o755)


board = BOARD.read_text()
ok(not any(w in board.lower() for w in ('wan', 'sim', 'internet', 'ping')), 'SIM, WAN, Internet and LAN client are not milestones')
ok('/nfi@11005000/boot-control' in board and 'mediatek,lk-ab0-nandx' in board, 'provider declared by binding and compatible')
cfg = (ROOT / 'distribution/openwrt/feed/system/boot-success/files/etc/config/boot_success').read_text()
ok("option armed '0'" in cfg, 'ships disarmed')

with tempfile.TemporaryDirectory() as t:
    d, (nv,) = fixture(t); jf(d)
    rc, st = run(d, armed=False)
    ok(rc == 0 and st['state'] == 'eligible' and nv.read_bytes() == b'\x01', 'disarmed: eligible, provider untouched', st)
with tempfile.TemporaryDirectory() as t:
    d, (nv,) = fixture(t, overlay=False, cooling=False); jf(d)
    rc, st = run(d, armed=True)
    ok(rc == 1 and st['state'] == 'not-eligible' and set(st['missing']) == {'root', 'cooling'} and nv.read_bytes() == b'\x01',
       'missing milestones: not acknowledged, provider untouched', st)
with tempfile.TemporaryDirectory() as t:
    d, (nv,) = fixture(t, running=False, watchdog='stopped'); jf(d)
    rc, st = run(d, armed=True)
    ok(rc == 1 and set(st['missing']) == {'services', 'watchdog'} and nv.read_bytes() == b'\x01', 'services and watchdog are milestones', st)
with tempfile.TemporaryDirectory() as t:
    d, (nv,) = fixture(t); jf(d)
    rc, st = run(d, armed=True)
    ok(rc == 0 and st['state'] == 'acknowledged' and nv.read_bytes() == b'\x00', 'armed, pending: one zero byte written and read back', st)
with tempfile.TemporaryDirectory() as t:
    d, (nv,) = fixture(t, providers=(('nfi@11005000/boot-control', b'\x00'),)); jf(d)
    before = nv.stat().st_mtime_ns
    rc, st = run(d, armed=True)
    ok(rc == 0 and st['state'] == 'acknowledged' and nv.stat().st_mtime_ns == before, 'already acknowledged: nothing written', st)
with tempfile.TemporaryDirectory() as t:
    d, files = fixture(t, providers=(('nfi@11005000/boot-control', b'\x01'), ('nfi@11005000/boot-control', b'\x01'))); jf(d)
    rc, st = run(d, armed=True)
    ok(rc == 1 and st['state'] == 'error' and all(f.read_bytes() == b'\x01' for f in files), 'ambiguous provider refused', st)
with tempfile.TemporaryDirectory() as t:
    d, (nv,) = fixture(t, providers=(('other@0/boot-control', b'\x01'),)); jf(d)
    rc, st = run(d, armed=True)
    ok(rc == 1 and st['state'] == 'error', 'provider at another node refused', st)
with tempfile.TemporaryDirectory() as t:
    d, (nv,) = fixture(t, compatible='vendor,other'); jf(d)
    rc, st = run(d, armed=True)
    ok(rc == 1 and st['state'] == 'error' and nv.read_bytes() == b'\x01', 'wrong compatible refused', st)
with tempfile.TemporaryDirectory() as t:
    d, (nv,) = fixture(t, providers=(('nfi@11005000/boot-control', b'\x01\x01'),)); jf(d)
    rc, st = run(d, armed=True)
    ok(rc == 1 and st['state'] == 'error' and nv.read_bytes() == b'\x01\x01', 'provider not one byte refused', st)
with tempfile.TemporaryDirectory() as t:
    d, (nv,) = fixture(t, providers=(('nfi@11005000/boot-control', b'\x07'),)); jf(d)
    rc, st = run(d, armed=True)
    ok(rc == 1 and st['state'] == 'error' and nv.read_bytes() == b'\x07', 'unexpected provider value refused', st)
with tempfile.TemporaryDirectory() as t:
    d, (nv,) = fixture(t); jf(d)
    (d / 'proc/cmdline').write_text('bootslot=a\n')
    (d / 'proc/mtd').write_text('mtd3: 00100000 00040000 "misc"\n')
    (d / 'dev').mkdir()
    part = d / 'dev/mtd3ro'
    def records(*counts):
        data = bytearray(b'\xff' * 1048576)
        for i, count in enumerate(counts):
            start = 2048 + 262144 * i
            data[start:start+16] = bytes.fromhex(f'00414230ffffffff0f{count:02x}01000e000100')
        part.write_bytes(data)
    def counter(action, armed=True, script=CHECK.with_name('retries')):
        env = dict(os.environ, BOOT_SUCCESS_ROOT=str(d), BOOT_SUCCESS_BOARD=str(BOARD),
                   BOOT_SUCCESS_STATUS=str(d / 'status.json'), BOOT_SUCCESS_UBUS=str(d / 'ubus'),
                   BOOT_SUCCESS_ARMED='1' if armed else '0', PATH=str(d) + ':' + os.environ['PATH'])
        return json.loads(subprocess.check_output(['sh', str(script), action], env=env))
    records(0, 0, 0, 0)
    ok(counter('reset')['count'] == 0 and nv.read_bytes() == b'\x01', 'zero is a no-op')
    records(4, 4, 4, 3)
    ok('error' in counter('reset') and nv.read_bytes() == b'\x01', 'conflicting copies block reset')
    records(4, 4, 4, 4)
    ok(counter('status')['count'] == 4 and 'error' in counter('reset', False) and nv.read_bytes() == b'\x01', 'read-only counter and disarmed reset')
    (d / 'proc/cmdline').write_text('bootslot=b\n')
    ok('error' in counter('reset') and nv.read_bytes() == b'\x01', 'other slot preferred')
    (d / 'proc/cmdline').write_text('bootslot=a\n')
    identity = d / 'var/run/unit-identity.json'
    identity.unlink()
    ok('error' in counter('reset') and nv.read_bytes() == b'\x01', 'manual reset honours health checks')
    identity.write_text('{"state":"provisioned"}')
    ok('error' in counter('reset') and nv.read_bytes() == b'\x00', 'NVMEM ack alone cannot claim readback')
    # Simulate the kernel updating all copies in response to acknowledgement.
    (d / 'retries').write_bytes(CHECK.with_name('retries').read_bytes())
    (d / 'check').write_text('#!/bin/sh\nfor i in 2057 264201 526345 788489; do printf "\\000" | dd of="$BOOT_SUCCESS_ROOT/dev/mtd3ro" bs=1 seek=$i conv=notrunc 2>/dev/null; done\n')
    (d / 'check').chmod(0o755)
    ok(counter('reset', script=d / 'retries')['count'] == 0, 'all four counters must clear')
print(json.dumps({'passed': True, 'checks': n}))
