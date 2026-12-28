#!/usr/bin/env python3
"""superconsole-cellular-netifd uci-defaults: the board-declared cellular wan interface.

Created when board.json declares network.wan protocol 'cellular' and no wan exists; an
existing wan is never changed; nothing is created for another WAN protocol. UCI and
jsonfilter are stubbed (the real path is proven on the E5, 29 Nov)."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SCRIPT = ROOT / 'product/superconsole/packages/feed/superconsole-cellular-netifd/files/etc/uci-defaults/90-superconsole-cellular-wan'
UCI = r'''#!/usr/bin/env python3
import json, sys
db = sys.argv[0] + '.json'
c = json.load(open(db))
a = [x for x in sys.argv[1:] if x != '-q']
if a[0] == 'get':
    parts = a[1].split('.')
    v = c['network'].get(parts[1])
    if v is not None and len(parts) == 3:
        v = v.get(parts[2])
    elif v is not None:
        v = v['type']
    if v is None: sys.exit(1)
    print(v)
elif a[0] == 'set':
    k, v = a[1].split('=', 1)
    parts = k.split('.')
    if len(parts) == 2: c['network'][parts[1]] = {'type': v}
    else: c['network'][parts[1]][parts[2]] = v
    c['pending'] = True
elif a[0] == 'commit':
    c['committed'] = c.pop('pending', False)
json.dump(c, open(db, 'w'))
'''
JF = r'''#!/usr/bin/env python3
import json, sys
d = json.load(open(sys.argv[sys.argv.index('-i') + 1]))
v = d.get('network', {}).get('wan', {}).get('protocol')
if v: print(v)
'''
n = 0


def ok(cond, name, detail=''):
    global n
    n += 1
    if not cond:
        sys.exit(f'FAIL {name}: {detail}')


def run(network, board):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        b = d / 'bin'
        b.mkdir()
        for name, body in (('uci', UCI), ('jsonfilter', JF), ('logger', '#!/bin/sh\nexit 0\n')):
            (b / name).write_text(body)
            (b / name).chmod(0o755)
        (b / 'uci.json').write_text(json.dumps({'network': network}))
        (d / 'board.json').write_text(json.dumps(board))
        env = dict(os.environ, PATH=f"{b}:{os.environ['PATH']}", SUPERCONSOLE_BOARD_JSON=str(d / 'board.json'))
        r = subprocess.run(['sh', str(SCRIPT)], capture_output=True, text=True, env=env)
        return r.returncode, json.loads((b / 'uci.json').read_text())


GENERATED = {'loopback': {'type': 'interface', 'proto': 'static'}, 'lan': {'type': 'interface', 'proto': 'static'}}
CELL = {'network': {'lan': {'ports': ['eth0', 'eth1'], 'protocol': 'static'}, 'wan': {'protocol': 'cellular'}}}

rc, c = run(dict(GENERATED), CELL)
ok(rc == 0 and c['network'].get('wan') == {'type': 'interface', 'proto': 'cellular'} and c.get('committed'),
   'board-declared cellular wan created', c)
rc, c = run({**GENERATED, 'wan': {'type': 'interface', 'proto': 'dhcp'}}, CELL)
ok(rc == 0 and c['network']['wan'] == {'type': 'interface', 'proto': 'dhcp'} and 'committed' not in c,
   'existing wan never changed', c)
rc, c = run(dict(GENERATED), {'network': {'wan': {'protocol': 'dhcp', 'device': 'eth1'}}})
ok(rc == 0 and 'wan' not in c['network'], 'other WAN protocol: nothing created', c)
rc, c = run(dict(GENERATED), {'network': {}})
ok(rc == 0 and 'wan' not in c['network'], 'no WAN declaration: nothing created', c)
print(json.dumps({'passed': True, 'checks': n}))
