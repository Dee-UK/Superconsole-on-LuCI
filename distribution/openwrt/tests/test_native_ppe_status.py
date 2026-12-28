#!/usr/bin/env python3
"""native-ppe-status: finds the device that reports the native PPE engine, classifies its
state and reports flows, traffic and faults; reports no capability without an engine."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
STATUS = ROOT / 'distribution/openwrt/feed/system/native-ppe-status/files/usr/libexec/native-ppe/status'
failures = []
checks = 0


def check(ok, name):
    global checks
    checks += 1
    print(('PASS ' if ok else 'FAIL ') + name)
    if not ok:
        failures.append(name)


def run(stats, op, hw='1'):
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        for n in ('lo', 'br-lan', 'eth0'):
            (d / 'net' / n).mkdir(parents=True)
        lines = ''.join(f'     native_ppe_{k}: {v}\n' for k, v in stats.items())
        (d / 'ethtool').write_text('#!/bin/sh\n[ "$2" = eth0 ] || exit 0\ncat <<"X"\nNIC statistics:\n' + lines + '     tx_bytes: 5\nX\n')
        (d / 'uci').write_text('#!/bin/sh\ncase "$*" in *flow_offloading_hw) echo ' + hw + ' ;; *) echo 1 ;; esac\n')
        for f in ('ethtool', 'uci'):
            (d / f).chmod(0o755)
        env = dict(os.environ, PATH=f'{d}:' + os.environ['PATH'], NATIVE_PPE_ETHTOOL=str(d / 'ethtool'), NATIVE_PPE_SYSNET=str(d / 'net'))
        r = subprocess.run(['sh', str(STATUS), op], capture_output=True, text=True, env=env, timeout=20)
        return json.loads(r.stdout)


BASE = {'present': 1, 'ready': 1, 'enabled': 1, 'dead': 0, 'quarantined': 0, 'active_up': 3, 'active_down': 4,
        'flow_limit': 512, 'engine_accepted': 374, 'engine_refused': 130, 'bytes_up': 10, 'bytes_down': 90,
        'packets_up': 1, 'packets_down': 2, 'hw_faults': 0, 'revokes': 17}
s = run(BASE, 'status')
check(s['state'] == 'active' and s['device'] == 'eth0' and s['flows']['active'] == 7 and s['flows']['refused'] == 130, 'enabled engine: active, flows summed')
check(s['traffic']['bytes_down'] == 90 and s['faults']['revocations'] == 17 and s['configured'] == {'software': True, 'hardware': True}, 'traffic, faults and firewall settings')
check(run(dict(BASE, enabled=0), 'status')['state'] == 'standby', 'ready but not enabled: standby')
check(run(dict(BASE, enabled=0, ready=0), 'status')['state'] == 'stopped', 'not ready: stopped')
check(run(dict(BASE, quarantined=1), 'status')['state'] == 'fault', 'quarantined: fault')
check(run(BASE, 'status', hw='0')['configured']['hardware'] is False, 'hardware offload off in the firewall')
check(run(BASE, 'capabilities') == {'features': {'acceleration': {'state': 'supported'}}}, 'engine present: capability acceleration')
check(run(dict(BASE, present=0), 'capabilities')['features']['acceleration']['state'] == 'temporarily_unavailable', 'missing statistics are unavailable, not hardware absence')
check('error' in run(dict(BASE, present=0), 'status'), 'no engine: status reports an error')
check('error' in run({k: v for k, v in BASE.items() if k != 'ready'}, 'status'), 'partial statistics do not fabricate stopped state')
check(run(BASE, 'status', hw='unknown')['configured']['hardware'] is None, 'unknown configuration remains unknown')
check(run(BASE, 'status', hw='yes')['configured']['hardware'] is True, 'native UCI boolean spellings accepted')
# Same RPC shape on a retained HNAT host, with no native PPE control path.
legacy = ROOT / 'distribution/openwrt/feed/system/legacy-hnat-status/files/usr/libexec/superconsole/acceleration'
with tempfile.TemporaryDirectory() as tmp:
    cmd = Path(tmp) / 'hwnat'
    cmd.write_text('#!/bin/sh\n[ "$*" = -g ] || exit 2\necho "$ROWS"\nexit "$RC"\n')
    cmd.chmod(0o755)
    def report(rows, rc=0):
        env = dict(os.environ, PATH=tmp + ':' + os.environ['PATH'], ROWS=rows, RC=str(rc))
        script = legacy.read_text().replace('/dev/hwnat0', '/dev/null')
        return json.loads(subprocess.check_output(['sh', '-c', script, 'test', 'status'], env=env))
    rows = 'IPv4_NAPT=(0)15 : private\nIPv6_5T_ROUTE=(1)88 : private\nTotal Entry Count = 2'
    check(report(rows) == {'engine': 'legacy-hnat', 'state': 'bound', 'flows': {'active': 2}},
          'legacy HNAT reports only the verified entry count')
    check(report('Total Entry Count = 0')['state'] == 'idle', 'zero bound entries')
    check(all('error' in result for result in [report(''), report(rows, 1), report('Total Entry Count = 1')]),
          'failed and incomplete listings stay unavailable')
print(f'{checks - len(failures)}/{checks} pass')
sys.exit(1 if failures else 0)
