#!/usr/bin/env python3
"""unit-identity RTL8189ES calibration provider: the profile built on the unit from its own
factory records equals the common encoder (calibration/profile.py encode_verified) byte for
byte, and every malformed, inconsistent or unrepresentable input is refused with nothing
served. Synthetic fixtures only (test-only locally administered address, no unit data)."""
import os
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PKG = ROOT / 'distribution/openwrt/feed/system/unit-identity/files'
CONF = ROOT / 'devices/er701/base-files/lib/board-identity/tplink,er701-5g-outdoor.conf'
PROFILE = runpy.run_path(str(ROOT / 'platform/kernel/common/wireless/rtl8189es/calibration/profile.py'))
OFFSET = 1271808
FW = 'er701/wifi-calibration.bin'
failures = []


def check(ok, name, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name)
    if not ok:
        failures.append((name, detail))


def mac(last, first='02'):  # built from octets: no address literals in the repository
    return ':'.join([first, '11', '22', '33', '44', last])


GOOD = ['2d' * 14, '2c' * 14, '2a' * 14, '29' * 14, '00' * 14, '11' * 14, '22' * 14, '30', '27']


def wlan(lines, size=OFFSET + 4096):
    raw = bytearray(size)
    rec = ('\n'.join(lines) + '\n').encode()
    raw[OFFSET:OFFSET + len(rec)] = rec
    return bytes(raw)


def tp(macs):
    body = b'\0' * 65900 + b''.join(b'{"id":"x","mac":"' + m.encode() + b'"}\0' for m in macs)
    return body + b'\0' * 1024


def run(parts, firmware=FW):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        pd = d / 'parts'
        pd.mkdir()
        for n, v in parts.items():
            (pd / n).write_bytes(v)
        lib = d / 'lib'
        (lib / 'unit-identity').mkdir(parents=True)
        (lib / 'functions.sh').write_text('board_name() { echo test; }\n')
        (lib / 'unit-identity/factory.sh').write_text(
            (PKG / 'lib/unit-identity/factory.sh').read_text().replace('. /lib/functions.sh', '. ' + str(lib / 'functions.sh')))
        (lib / 'unit-identity/rtl8189es.sh').write_text((PKG / 'lib/unit-identity/rtl8189es.sh').read_text())
        body = (PKG / 'etc/hotplug.d/firmware/11-rtl8189es-calibration').read_text()
        body = body.replace('. /lib/unit-identity/', '. ' + str(lib / 'unit-identity') + '/').replace('/var/run/unit-calibration', str(d / 'status'))
        (d / 'run.sh').write_text(body)
        env = dict(os.environ, ACTION='add', FIRMWARE=firmware, UNIT_IDENTITY_DRY_RUN='1',
                   UNIT_IDENTITY_CONF=str(CONF), UNIT_IDENTITY_PART_DIR=str(pd), TMPDIR=str(d))
        r = subprocess.run(['sh', str(d / 'run.sh')], capture_output=True, env=env)
        state = d / 'status' / 'wifi-calibration.bin.state'
        return r.stdout, state.read_text().strip() if state.exists() else None, r.stderr.decode()


rf = ''.join('%s: %s\n' % (k, v) for k, v in zip(PROFILE['FIELDS'], GOOD)).encode()
want = PROFILE['encode_verified'](('\n'.join(GOOD) + '\n').encode(), ('\n'.join(GOOD) + '\n').encode(), mac('56'), rf)
parts = {'wlan_a': wlan(GOOD), 'wlan_b': wlan(GOOD), 'tp_data': tp([mac('56')])}
out, st, err = run(parts)
check(out == want and len(out) == 128, 'profile equals common encode_verified byte for byte', (out.hex(), want.hex(), err))
check(st == 'loaded: wlan_a/wlan_b', 'status records loaded', st)

out, st, _ = run({**parts, 'tp_data': tp([mac('56').upper()])})
check(out == want, 'MAC case does not change the profile')

out, st, _ = run(parts, firmware='other.bin')
check(out == b'' and st is None, 'other firmware names are ignored')

cases = {
    'redundant records disagree': {**parts, 'wlan_b': wlan(GOOD[:7] + ['31', '27'])},
    'redundant partition missing': {k: v for k, v in parts.items() if k != 'wlan_b'},
    'MAC partition missing': {k: v for k, v in parts.items() if k != 'tp_data'},
    'malformed array': {**parts, 'wlan_a': wlan(['2d' * 13] + GOOD[1:]), 'wlan_b': wlan(['2d' * 13] + GOOD[1:])},
    'record moved': {**parts, 'wlan_a': wlan(GOOD)[:OFFSET] + b'\0' * 512 + wlan(GOOD)[OFFSET:], 'wlan_b': wlan(GOOD)[:OFFSET] + b'\0' * 512 + wlan(GOOD)[OFFSET:]},
    'hex scalar': {**parts, 'wlan_a': wlan(GOOD[:7] + ['1e', '27']), 'wlan_b': wlan(GOOD[:7] + ['1e', '27'])},
    'power index above 63': {**parts, 'wlan_a': wlan(['40' * 14] + GOOD[1:]), 'wlan_b': wlan(['40' * 14] + GOOD[1:])},
    'two-stream difference': {**parts, 'wlan_a': wlan(GOOD[:4] + ['01' * 14] + GOOD[5:]), 'wlan_b': wlan(GOOD[:4] + ['01' * 14] + GOOD[5:])},
    'channel-varying difference': {**parts, 'wlan_a': wlan(GOOD[:5] + ['11' * 13 + '22'] + GOOD[6:]), 'wlan_b': wlan(GOOD[:5] + ['11' * 13 + '22'] + GOOD[6:])},
    'packed difference': {**parts, 'wlan_a': wlan(GOOD[:5] + ['12' * 14] + GOOD[6:]), 'wlan_b': wlan(GOOD[:5] + ['12' * 14] + GOOD[6:])},
    'thermal above 63': {**parts, 'wlan_a': wlan(GOOD[:7] + ['64', '27']), 'wlan_b': wlan(GOOD[:7] + ['64', '27'])},
    'two MACs': {**parts, 'tp_data': tp([mac('56'), mac('57')])},
    'no MAC': {**parts, 'tp_data': tp([])},
    'multicast MAC': {**parts, 'tp_data': tp([mac('56', '03')])},
    'zero MAC': {**parts, 'tp_data': tp([':'.join(['00'] * 6)])},
}
for name, p in cases.items():
    out, st, _ = run(p)
    check(out == b'' and (st or '').startswith('refused'), 'refused: ' + name, (out, st))
    # the common encoder agrees that these inputs are invalid (where it sees them)
for name in ('power index above 63', 'two-stream difference', 'channel-varying difference', 'packed difference', 'thermal above 63', 'hex scalar'):
    a = cases[name]['wlan_a'][OFFSET:OFFSET + 400].split(b'\0')[0]
    try:
        PROFILE['encode'](a, mac('56'), b''.join(b'%s: %s\n' % (k.encode(), v) for k, v in zip(PROFILE['FIELDS'], a.split(b'\n'))))
        check(False, 'common encoder also refuses: ' + name)
    except ValueError:
        check(True, 'common encoder also refuses: ' + name)


def install(parts, stale=None, fstype='tmpfs', param=''):
    """Native preinit path (unit-identity r2): the profile goes to a RAM directory named by
    firmware_class.path; any copy in the persistent /lib/firmware is removed."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        pd = d / 'parts'
        pd.mkdir()
        for n, v in parts.items():
            (pd / n).write_bytes(v)
        legacy, ram = d / 'firmware', d / 'ram'
        if stale is not None:
            (legacy / 'er701').mkdir(parents=True)
            (legacy / FW).write_bytes(stale)
            (ram / 'er701').mkdir(parents=True)
            (ram / FW).write_bytes(stale)
        (d / 'param').write_text(param)
        (d / 'mounts').write_text(f'/dev/root / squashfs ro 0 0\nramdisk {d} {fstype} rw 0 0\n')
        lib = d / 'lib'
        (lib / 'unit-identity').mkdir(parents=True)
        (lib / 'functions.sh').write_text('board_name() { echo test; }\n')
        (lib / 'unit-identity/factory.sh').write_text(
            (PKG / 'lib/unit-identity/factory.sh').read_text().replace('. /lib/functions.sh', '. ' + str(lib / 'functions.sh')))
        (lib / 'unit-identity/rtl8189es.sh').write_text((PKG / 'lib/unit-identity/rtl8189es.sh').read_text())
        hook = (PKG / 'lib/preinit/81_unit_rtl8189es_calibration').read_text()
        hook = hook.replace('. /lib/unit-identity/', '. ' + str(lib / 'unit-identity') + '/')
        (d / 'run.sh').write_text('boot_hook_add() { :; }\n' + hook + '\nunit_rtl8189es_calibration\n')
        env = dict(os.environ, UNIT_IDENTITY_DRY_RUN='1', UNIT_IDENTITY_CONF=str(CONF), UNIT_IDENTITY_PART_DIR=str(pd),
                   UI_CAL_STATUS=str(d / 'status'), TMPDIR=str(d), UI_FW_RAM=str(ram), UI_FW_LEGACY=str(legacy),
                   UI_FW_PARAM=str(d / 'param'), UI_MOUNTS=str(d / 'mounts'))
        r = subprocess.run(['sh', str(d / 'run.sh')], capture_output=True, env=env)
        f = ram / FW
        data = f.read_bytes() if f.exists() else None
        mode = (f.stat().st_mode & 0o777) if f.exists() else None
        state = d / 'status' / 'wifi-calibration.bin.state'
        left = sorted(x.name for x in (ram / 'er701').iterdir()) if (ram / 'er701').exists() else []
        return {'data': data, 'mode': mode, 'st': state.read_text().strip() if state.exists() else None, 'left': left,
                'err': r.stderr.decode(), 'legacy': (legacy / FW).exists(), 'param': (d / 'param').read_text(), 'ram': str(ram)}


o = install(parts)
check(o['data'] == want, 'preinit install writes the profile to RAM, equal to encode_verified', o['err'])
check(o['mode'] == 0o600 and o['st'] == 'loaded: wlan_a/wlan_b' and o['left'] == ['wifi-calibration.bin'],
      'installed owner-only, status loaded, no temporary file', (oct(o['mode'] or 0), o['st'], o['left']))
check(o['param'] == o['ram'], 'firmware search path names the RAM directory (no trailing newline)', repr(o['param']))
o = install(parts, stale=b'old' * 10)
check(o['data'] == want and not o['legacy'], 'a copy left in persistent /lib/firmware by an earlier release is removed', o)
o = install({**parts, 'wlan_b': wlan(GOOD[:7] + ['31', '27'])}, stale=b'old' * 10)
check(o['data'] is None and (o['st'] or '').startswith('refused:') and o['left'] == [] and not o['legacy'],
      'refusal removes stale profiles (RAM and persistent) and writes nothing', (o['st'], o['left'], o['err']))
o = install({k: v for k, v in parts.items() if k != 'tp_data'})
check(o['data'] is None and o['st'] == 'refused: factory partition missing', 'missing factory partition refused', o['st'])
o = install(parts, stale=b'old' * 10, fstype='ext4')
check(o['data'] != want and 'not RAM-backed' in (o['st'] or '') and not o['legacy'] and o['param'] == '',
      'a directory not on tmpfs/ramfs is refused; nothing installed, search path untouched', (o['st'], o['param']))
o = install(parts, param='/somewhere/else')
check(o['data'] is None and 'already set' in (o['st'] or '') and o['param'] == '/somewhere/else',
      'a search path already naming another directory is left alone and the install refused', (o['st'], o['param']))
src = (PKG / 'lib/preinit/81_unit_rtl8189es_calibration').read_text()
check('ui_rtl8189es_install "$UI_FW_RAM"' in src and 'ui_rtl8189es_install /lib/firmware' not in src,
      'preinit never installs into the persistent /lib/firmware')

print('%d failure(s)' % len(failures))
sys.exit(1 if failures else 0)
