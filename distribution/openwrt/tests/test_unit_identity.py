#!/usr/bin/env python3
"""unit-identity: board.d identity and firmware-hotplug wireless calibration.

Identity: same addresses as SC-KERNEL's domain-separated-local-v1
(platform/kernel/common/tools/prepare-identity-dt.py); explicit stock addresses win;
collisions and invalid records apply nothing; the outcome is recorded.
Calibration: serves only a validated unit calibration (chip id, pre-calibration flag,
length, factory MAC) and refuses otherwise.

SC_UNIT_IDENTITY_TREE=<extracted rootfs> runs the same cases against the files installed in
an image instead of the source tree; --results PATH writes the passed case names (used by
runtime-image-report.py). The factory fixture is read-only and must be unchanged after
every run."""
import hashlib
import json
import os
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TREE = os.environ.get('SC_UNIT_IDENTITY_TREE')
if TREE:
    PKG = Path(TREE)
    CONF, = (PKG / 'lib/board-identity').glob('*.conf')
else:
    PKG = ROOT / 'distribution/openwrt/feed/system/unit-identity/files'
    CONF = ROOT / 'devices/e5-250ma/base-files/lib/board-identity/mediatek,evb6890v1_64_cpe.conf'
RESULTS = sys.argv[sys.argv.index('--results') + 1] if '--results' in sys.argv else None
tool = runpy.run_path(str(ROOT / 'platform/kernel/common/tools/prepare-identity-dt.py'), run_name='x')


def fixture(last):  # test-only locally administered addresses, built to avoid literals
    return ':'.join(['02', '11', '22', '33', '44', last])


BR, W2, W5 = fixture('56'), fixture('57'), fixture('58')
EXPLICIT = ':'.join(['02', 'aa', 'bb', 'cc', 'dd', '01'])
FACT = [f"option macbr '{BR}'", f"option mac24g '{W2}'", f"option mac5g '{W5}'"]


passed = []


def check(cond, name, detail=''):
    if not cond:
        sys.exit(f'FAIL {name}: {detail}')
    passed.append(name)


def cal(mac, chip=b'\x15\x79', precal=0, size=131072):
    data = bytearray(size)
    data[0:2] = chip
    data[4:10] = bytes.fromhex(mac.replace(':', ''))
    if size > 98:
        data[98] = precal
    return bytes(data)


def run(script, factory_lines=None, files=None, env_extra=None):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        f = d / 'fac'
        f.mkdir()
        if factory_lines is not None:
            (f / 'factory_conf').write_text('\n'.join(factory_lines) + '\n')
        for n, v in (files or {}).items():
            (f / n).write_bytes(v if isinstance(v, bytes) else v.encode())
        for x in f.iterdir():
            x.chmod(0o444)
        f.chmod(0o555)
        before = {x.name: hashlib.sha256(x.read_bytes()).hexdigest() for x in f.iterdir()}
        lib = d / 'lib'
        (lib / 'unit-identity').mkdir(parents=True)
        (lib / 'functions.sh').write_text('board_name() { echo test; }\n')
        helper = (PKG / 'lib/unit-identity/factory.sh').read_text().replace('. /lib/functions.sh', '. ' + str(lib / 'functions.sh'))
        (lib / 'unit-identity/factory.sh').write_text(helper)
        body = (PKG / script).read_text().replace('. /lib/unit-identity/factory.sh', '. ' + str(lib / 'unit-identity/factory.sh'))
        s = d / 'run.sh'
        s.write_text(body)
        status = d / 'status.json'
        env = dict(os.environ, UNIT_IDENTITY_DRY_RUN='1', UNIT_IDENTITY_FACTORY_DIR=str(f),
                   UNIT_IDENTITY_CONF=str(CONF), UNIT_IDENTITY_STATUS=str(status), **(env_extra or {}))
        try:
            r = subprocess.run(['sh', str(s)], capture_output=True, text=True, env=env)
            after = {x.name: hashlib.sha256(x.read_bytes()).hexdigest() for x in f.iterdir()}
        finally:
            f.chmod(0o755)
        check(after == before, 'factory-read-only: factory fixture unchanged', (before, after))
        out = [l.split() for l in r.stdout.splitlines() if l.strip()]
        st = json.loads(status.read_text()) if status.exists() else None
        return out, st, r.stderr




# Identity -------------------------------------------------------------------------
ID = 'etc/board.d/04_unit_identity'
profile = {'version': 1, 'ethernet-policy': 'domain-separated-local-v1',
           'ethernet-nodes': ['/ethernet@15100000/mac@0', '/ethernet@15100000/mac@1'],
           'wireless-nodes': {'wifi-2ghz': {'path': '/w2', 'property': 'e', 'size': 16, 'mac-offset': 4},
                              'wifi-5ghz': {'path': '/w5', 'property': 'e', 'size': 16, 'mac-offset': 4}}}
rec = {'bridge': tool['mac'](BR), 'wifi-2ghz': tool['mac'](W2), 'wifi-5ghz': tool['mac'](W5)}
before = {p: {} for p in profile['ethernet-nodes']}
before['/w2'] = {'e': b'\0' * 4 + rec['wifi-2ghz'] + b'\0' * 6}
before['/w5'] = {'e': b'\0' * 4 + rec['wifi-5ghz'] + b'\0' * 6}
want = {k: ':'.join(f'{x:02x}' for x in v) for k, v in tool['allocation'](profile, rec, before).items()}

out, st, err = run(ID, FACT)
got = dict(out)
check(got.get('br-lan') == BR, 'bridge keeps factory macbr', (got, err))
check(got.get('eth0') == want['/ethernet@15100000/mac@0'] and got.get('eth1') == want['/ethernet@15100000/mac@1'],
      'derived addresses equal SC-KERNEL domain-separated-local-v1', got)
check(int(got['eth0'][:2], 16) & 3 == 2, 'locally administered unicast')
check(st['state'] == 'provisioned' and st['ports']['eth0']['source'] == 'derived', 'status records provisioned/derived', st)

out, st, _ = run(ID, FACT, {'mac0': EXPLICIT})
got = dict(out)
check(got.get('eth0') == EXPLICIT and st['ports']['eth0']['source'] == 'explicit', 'explicit stock address wins', got)

out, st, err = run(ID, FACT, {'mac0': W2.upper()})
check(out == [] and st['state'] == 'invalid' and 'collides' in st['reason'] and 'ERROR' in err,
      'case-insensitive collision applies nothing and is reported', (out, st, err))

out, st, _ = run(ID, FACT, {'mac0': 'not-a-mac'})
check(out == [] and st['state'] == 'invalid', 'invalid explicit record applies nothing', (out, st))

out, st, _ = run(ID, FACT[:2])
check(out == [] and st['state'] == 'invalid', 'incomplete factory record applies nothing', (out, st))

out, st, _ = run(ID, None)
check(out == [] and st['state'] == 'unprovisioned', 'missing factory record is observable', (out, st))

# Native DSA (hardware-identity v2 native-interface-roles): where the user port lan1 exists,
# it is provisioned with its conduit eth1's allocation and eth1 keeps that address.
with tempfile.TemporaryDirectory() as sysfs:
    (Path(sysfs) / 'lan1').mkdir()
    out, st, err = run(ID, FACT, env_extra={'UNIT_IDENTITY_SYSFS': sysfs})
    got = dict(out)
    check(got.get('lan1') == want['/ethernet@15100000/mac@1'] == got.get('eth1') and got.get('eth0') == want['/ethernet@15100000/mac@0'],
          'switch-dsa-physical-identity: lan1 carries the eth1 allocation, conduit related', (got, err))
    check(st['state'] == 'provisioned' and 'lan1' in st['ports'], 'DSA user port recorded', st)
with tempfile.TemporaryDirectory() as sysfs:
    out, st, _ = run(ID, FACT, env_extra={'UNIT_IDENTITY_SYSFS': sysfs})
    check('lan1' not in dict(out), 'no DSA user port: swconfig identity unchanged', out)

# Bridge address (uci-defaults) ----------------------------------------------------
# netifd applies board.json network_device addresses to physical ports only; the bridge
# device section that config_generate writes must carry the provisioned address itself.
BRIDGE = 'etc/uci-defaults/15_unit_identity_bridge'
UCI_STUB = r'''#!/usr/bin/env python3
import json, sys
db = sys.argv[0] + '.json'
cfg = json.load(open(db))
a = [x for x in sys.argv[1:] if x != '-q']
if a[0] == 'show':
    for s in cfg['sections']:
        print(f"network.{s['id']}={s['type']}")
        for k, v in s['opts'].items():
            print(f"network.{s['id']}.{k}='{v}'")
elif a[0] == 'get':
    _, sid, opt = a[1].split('.', 2)
    for s in cfg['sections']:
        if s['id'] == sid and opt in s['opts']:
            print(s['opts'][opt]); sys.exit(0)
    sys.exit(1)
elif a[0] == 'set':
    key, val = a[1].split('=', 1)
    _, sid, opt = key.split('.', 2)
    for s in cfg['sections']:
        if s['id'] == sid:
            s['opts'][opt] = val
    cfg['pending'] = True
elif a[0] == 'commit':
    cfg['committed'] = cfg.pop('pending', False)
json.dump(cfg, open(db, 'w'))
'''
JF_STUB = r'''#!/usr/bin/env python3
import json, re, sys
d = json.load(open(sys.argv[sys.argv.index('-i') + 1]))
m = re.fullmatch(r"@\.network_device\['([^']+)'\]\.macaddr", sys.argv[sys.argv.index('-e') + 1])
v = d.get('network_device', {}).get(m.group(1), {}).get('macaddr') if m else None
if v: print(v)
'''


def bridge_run(sections, board):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        b = d / 'bin'
        b.mkdir()
        for n, body in (('uci', UCI_STUB), ('jsonfilter', JF_STUB), ('logger', '#!/bin/sh\nexit 0\n')):
            (b / n).write_text(body)
            (b / n).chmod(0o755)
        (b / 'uci.json').write_text(json.dumps({'sections': sections}))
        (d / 'board.json').write_text(json.dumps(board))
        env = dict(os.environ, PATH=f"{b}:{os.environ['PATH']}", UNIT_IDENTITY_BOARD=str(d / 'board.json'))
        r = subprocess.run(['sh', str(PKG / BRIDGE)], capture_output=True, text=True, env=env)
        return r.returncode, json.loads((b / 'uci.json').read_text())


def generated(extra=None):  # what config_generate writes for the E5 board.json
    br = {'id': '@device[0]', 'type': 'device', 'opts': {'name': 'br-lan', 'type': 'bridge', **(extra or {})}}
    return [{'id': 'loopback', 'type': 'interface', 'opts': {'device': 'lo'}}, br,
            {'id': 'lan', 'type': 'interface', 'opts': {'device': 'br-lan'}}]


E0, E1 = want['/ethernet@15100000/mac@0'], want['/ethernet@15100000/mac@1']
BOARD = {'network_device': {'br-lan': {'macaddr': BR}, 'eth0': {'macaddr': E0}, 'eth1': {'macaddr': E1}}}
rc, cfg = bridge_run(generated(), BOARD)
br = cfg['sections'][1]['opts']
check(rc == 0 and br.get('macaddr') == BR and cfg.get('committed'), 'bridge address applied to the UCI bridge device', (rc, cfg))
check(not any('macaddr' in s['opts'] for s in cfg['sections'] if s['id'] != '@device[0]'),
      'bridge step leaves port and interface sections unchanged', cfg)
OTHER = ':'.join(['02', '99', '88', '77', '66', '55'])
rc, cfg = bridge_run(generated({'macaddr': OTHER}), BOARD)
check(rc == 0 and cfg['sections'][1]['opts']['macaddr'] == OTHER and 'committed' not in cfg,
      'existing bridge address never changed', cfg)
rc, cfg = bridge_run(generated(), {'network_device': {'eth0': {'macaddr': E0}}})
check(rc == 0 and 'macaddr' not in cfg['sections'][1]['opts'], 'no provisioned bridge address, nothing applied', cfg)

# Calibration ----------------------------------------------------------------------
CAL = 'etc/hotplug.d/firmware/10-unit-calibration'
FW2 = {'ACTION': 'add', 'FIRMWARE': 'mediatek/calibration/wifi-2g.bin'}
good = {'e2p-2g': cal(W2), 'e2p-5g': cal(W5)}
out, _, err = run(CAL, FACT, good, FW2)
check(out == [['load', 'mediatek/calibration/wifi-2g.bin', 'e2p-2g', '0', '3584']], 'valid calibration served', (out, err))
for name, files in [('wrong chip id', {'e2p-2g': cal(W2, chip=b'\x16\x79')}),
                    ('pre-calibration flag set', {'e2p-2g': cal(W2, precal=1)}),
                    ('calibration MAC differs from factory', {'e2p-2g': cal(W5)}),
                    ('short file', {'e2p-2g': cal(W2, size=1024)}),
                    ('missing file', {})]:
    out, _, err = run(CAL, FACT, files, FW2)
    check(out == [] and 'refused' in err, 'calibration refused: ' + name, (out, err))
out, _, err = run(CAL, None, good, FW2)
check(out == [] and 'refused' in err, 'calibration refused: factory identity record missing', (out, err))
out, _, _ = run(CAL, FACT, good, {'ACTION': 'add', 'FIRMWARE': 'mediatek/mt7915_wa.bin'})
check(out == [], 'other firmware requests are not handled here', out)
if RESULTS:
    Path(RESULTS).write_text(json.dumps({'tree': TREE, 'shell': 'sh', 'passed': passed}, indent=1) + '\n')
print(f'{len(passed)} unit identity and calibration checks passed')
