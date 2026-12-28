#!/usr/bin/env python3
"""SuperConsole functional acceptance on a unit, through the path the browser uses.

Every call goes as LuCI sends it: JSON-RPC over HTTPS to /ubus with an rpcd session, with
the argument shapes the restored pages build (product/superconsole/ui). A short-lived
session scoped to the SuperConsole objects is created over SSH for the run and destroyed
after it; no password is used. Replies are saved (--record) so the UI tests can render the
real pages from them.

  superconsole-acceptance.py --host H --ssh "ssh -i KEY root@H" [--record DIR] [--writes]

Without --writes only reads run. With --writes (owner approval per run) each write runs and
is reverted, with readback: radio mode, LTE band set, cell lock, a short scan, whitelist
validate+build (no install), and one AT write. Exit 1 if any check fails.
"""
import argparse
import json
import shlex
import ssl
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

results = []


def check(name, ok, detail=''):
    results.append({'check': name, 'ok': bool(ok), 'detail': detail})
    print(('PASS ' if ok else 'FAIL ') + name + (': ' + detail if detail else ''), flush=True)
    return ok


class Unit:
    def __init__(self, host, ssh, record):
        self.url = 'https://%s/ubus' % host
        self.ssh = shlex.split(ssh)
        self.record = Path(record) if record else None
        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE  # the unit's own self-signed certificate
        self.sid = None
        self.n = 0

    def shell(self, script):
        return subprocess.run(self.ssh + [script], capture_output=True, text=True, timeout=60).stdout

    def open(self):
        sid = json.loads(self.shell('ubus call session create \'{"timeout":1800}\''))['ubus_rpc_session']
        grant = {'ubus_rpc_session': sid, 'scope': 'ubus',
                 'objects': [['superconsole.system', '*'], ['superconsole.radio', '*'], ['superconsole.cellular', '*'],
                             ['superconsole.jobs', '*'], ['superconsole.at', '*'], ['superconsole.sim', '*'],
                             ['superconsole.messages', '*'], ['session', 'access']]}
        self.shell("ubus call session grant '%s'" % json.dumps(grant))
        self.sid = sid

    def close(self):
        if self.sid:
            self.shell("ubus call session destroy '%s'" % json.dumps({'ubus_rpc_session': self.sid}))

    def call(self, obj, method, args=None, timeout=120):
        self.n += 1
        body = json.dumps({'jsonrpc': '2.0', 'id': self.n, 'method': 'call',
                           'params': [self.sid, obj, method, args if args is not None else {}]}).encode()
        req = urllib.request.Request(self.url, body, {'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, context=self.ctx, timeout=timeout) as r:
            reply = json.loads(r.read())
        res = reply.get('result') or [reply.get('error', {}).get('code', -1)]
        code, data = res[0], (res[1] if len(res) > 1 else None)
        if self.record and code == 0:
            self.record.mkdir(parents=True, exist_ok=True)
            (self.record / ('%s.%s.json' % (obj, method))).write_text(json.dumps(data, indent=1))
        return code, data


def v(reply):
    code, data = reply
    return data.get('value') if code == 0 and isinstance(data, dict) and data.get('ok') else None


def err(reply):
    code, data = reply
    if code != 0:
        return 'ubus code %s' % code
    return (data or {}).get('error', {}).get('code') if isinstance(data, dict) and not data.get('ok') else None


def wait_job(u, kind, seconds):
    end = time.time() + seconds
    while time.time() < end:
        jobs = (v(u.call('superconsole.jobs', 'list')) or {}).get('jobs') or []
        j = next((x for x in jobs if x.get('kind') == kind), None)
        if j and j.get('state') == 'finished':
            return j
        time.sleep(3)
    return None


def submit(u, method, kind, data):
    # Exactly the pages' request: no state_hash (absent, never null), confirmed true.
    r = u.call('superconsole.radio', method, {'kind': kind, 'data': data, 'confirmed': True})
    return r, err(r)


def reads(u):
    caps = v(u.call('superconsole.system', 'get_capabilities')) or {}
    f = caps.get('features') or {}
    check('capabilities', caps.get('provider') not in (None, 'unavailable'), caps.get('provider', ''))
    s = v(u.call('superconsole.radio', 'get_status'))
    serving = (s or {}).get('serving') or [{}]
    check('status', s and s.get('connection') == 'registered' and serving[0].get('pci') is not None and serving[0].get('rsrp') is not None,
          '%s PCI %s RSRP %s' % ((s or {}).get('mode'), serving[0].get('pci'), serving[0].get('rsrp')))
    cfg = v(u.call('superconsole.radio', 'get_config'))
    check('config read', cfg and cfg.get('mode') is not None, 'mode %s' % (cfg or {}).get('mode'))
    for m in ('get_locks', 'get_scan', 'get_whitelist'):
        r = u.call('superconsole.radio', m)
        check(m, err(r) is None, str(err(r) or ''))
    check('jobs list', isinstance((v(u.call('superconsole.jobs', 'list')) or {}).get('jobs'), list))
    if (f.get('at.console') or {}).get('state') == 'supported':
        r = v(u.call('superconsole.at', 'read', {'command': 'ATI'}))
        check('AT read', r and 'OK' in (r.get('response') or ''), (r or {}).get('response', '')[:40].replace('\r', ' ').replace('\n', ' '))
    prof = v(u.call('superconsole.cellular', 'get_profiles'))
    check('cellular profiles', prof is not None and isinstance(prof.get('profiles'), list), '%d profiles, %s' % (len((prof or {}).get('profiles') or []), (prof or {}).get('source')))
    act = v(u.call('superconsole.cellular', 'get_activation'))
    check('cellular activation status', act is not None and 'available' in act, 'available %s %s' % ((act or {}).get('available'), (act or {}).get('reason') or ''))
    check('roaming policy read', v(u.call('superconsole.cellular', 'get_roaming')) is not None)
    # Values are not printed: the SIM block carries (masked) identities.
    check('SIM status read', isinstance(v(u.call('superconsole.sim', 'get_status')), dict))
    if (f.get('sms') or {}).get('state') == 'supported':
        check('messages status read', isinstance(v(u.call('superconsole.messages', 'get_status')), dict))
        code, r = u.call('superconsole.messages', 'list_messages', {'source': 'received', 'offset': 0, 'limit': 5})
        r = r if isinstance(r, dict) else {}
        check('received messages list', code == 0 and r.get('ok') is True, 'ubus %s %s' % (code, (r.get('error') or {}).get('code', '')))
    # The pages' write request shape reaches the method (no ubus-level refusal).
    r = u.call('superconsole.radio', 'start_scan', {'kind': 'scan', 'data': {}, 'confirmed': False})
    check('write request reaches the method', r[0] == 0, 'reply %s' % (err(r) or 'ok'))
    return cfg, s


def writes(u, cfg, status, only=None):
    # Invariant: every group leaves the radio mode as it found the unit (30 Nov: a full run
    # ended in 4G only although each step had verified its own readback).
    start_mode = cfg['mode']
    last = [None]

    def run(group):
        if last[0] is not None:
            time.sleep(10)
            now = (v(u.call('superconsole.radio', 'get_config')) or {}).get('mode')
            check('mode unchanged after ' + last[0], now == start_mode, 'mode %s (start %s)' % (now, start_mode))
        if not only or group in only:
            last[0] = group
            return True
        return False
    if run('mode'):
        # 1. Radio mode: to another supported mode and back.
        modes = [m['id'] for m in cfg.get('modes', [])]
        target = next((m for m in modes if m != cfg['mode']), None)
        base = {'expected_hex': cfg['expected_hex'], 'expected_mode': cfg['mode'],
                'lte': cfg['groups']['LTE']['allowed'], 'nr': cfg['groups']['NR']['allowed']}
        for label, data, kind in (('mode change', dict(base, mode=target), 'config'), ('mode restore', {}, 'restore_config')):
            if kind == 'config':
                p = u.call('superconsole.radio', 'plan_config', {'kind': 'config', 'data': data})
                check(label + ': plan', err(p) is None, str(err(p) or ''))
            r, e = submit(u, 'apply_config', kind, data)
            j = wait_job(u, 'radio.config' if kind == 'config' else 'radio.config_restore', 180) if e is None else None
            now = v(u.call('superconsole.radio', 'get_config')) or {}
            want = target if kind == 'config' else cfg['mode']
            check(label, e is None and j and j.get('outcome') == 'verified' and now.get('mode') == want,
                  'submit %s, job %s, mode now %s (want %s)' % (e or 'ok', j and j.get('outcome'), now.get('mode'), want))
            if kind == 'config':
                time.sleep(20)
    if run('band'):
        # 2. LTE band set: drop one allowed LTE band (never the serving band), then restore.
        cfg2 = v(u.call('superconsole.radio', 'get_config')) or cfg
        serving = ((status or {}).get('serving') or [{}])[0].get('band', '')
        lte = cfg2['groups']['LTE']['allowed']
        drop = next((b for b in reversed(lte) if 'B%d' % b != serving), None)
        data = {'expected_hex': cfg2['expected_hex'], 'expected_mode': cfg2['mode'], 'mode': cfg2['mode'],
                'lte': [b for b in lte if b != drop], 'nr': cfg2['groups']['NR']['allowed']}
        r, e = submit(u, 'apply_config', 'config', data)
        j = wait_job(u, 'radio.config', 180) if e is None else None
        now = v(u.call('superconsole.radio', 'get_config')) or {}
        check('band change (drop B%s)' % drop, e is None and j and drop not in now.get('groups', {}).get('LTE', {}).get('allowed', [drop]),
              'submit %s, job %s' % (e or 'ok', j and j.get('outcome')))
        time.sleep(20)
        r, e = submit(u, 'apply_config', 'restore_config', {})
        j = wait_job(u, 'radio.config_restore', 180) if e is None else None
        now = v(u.call('superconsole.radio', 'get_config')) or {}
        check('band restore', e is None and j and drop in now.get('groups', {}).get('LTE', {}).get('allowed', []),
              'submit %s, job %s' % (e or 'ok', j and j.get('outcome')))
        time.sleep(20)
    if run('cells'):
        # 3. Cell lock to the current serving cell, then clear. Wait for a registered serving cell
        # with a channel and PCI: after the mode and band restores the modem re-registers.
        c = {}
        for _ in range(40):
            st = v(u.call('superconsole.radio', 'get_status')) or {}
            c = (st.get('serving') or [{}])[0]
            if st.get('connection') == 'registered' and c.get('channel') is not None and c.get('pci') is not None:
                break
            time.sleep(5)
        check('re-registered before cell lock', c.get('channel') is not None, '%s %s/%s/%s' % (c.get('rat'), c.get('band'), c.get('channel'), c.get('pci')))
        cell = {'rat': c.get('rat', '').lower(), 'band': str(c.get('band', '')).lstrip('BNbn'), 'channel': str(c.get('channel')), 'pci': str(c.get('pci'))}
        for label, data in (('cell lock', {'clear': False, 'cells': [cell]}), ('cell lock clear', {'clear': True, 'cells': []})):
            r, e = submit(u, 'set_locks', 'cells', data)
            j = wait_job(u, 'radio.cell_lock', 120) if e is None else None
            locks = u.call('superconsole.radio', 'get_locks')
            check(label, e is None and j and j.get('outcome') != 'failed', 'submit %s, job %s %s; locks %s' % (
                e or 'ok', j and j.get('outcome'), (j or {}).get('detail', {}).get('message') or '', json.dumps(v(locks))[:160]))
            time.sleep(15)
    if run('scan'):
        # 4. A short scan (60 s).
        r, e = submit(u, 'start_scan', 'scan', {'rat': 0, 'seconds': 60, 'backend': 'sdk'})
        j = wait_job(u, 'radio.scan', 300) if e is None else None
        sc = v(u.call('superconsole.radio', 'get_scan')) or {}
        # Judged by the scan's own record, not only the job: a refused scan must not pass.
        check('scan', e is None and j and j.get('outcome') != 'failed' and sc.get('outcome') != 'failed' and len(sc.get('cells') or []) > 0,
              'submit %s, job %s, scan %s %s; cells %s' % (e or 'ok', j and j.get('outcome'), sc.get('outcome'),
                                                          (sc.get('error') or '')[:80], len(sc.get('cells') or [])))
    if run('whitelist'):
        # 5. Whitelist: validate and build only (no install).
        text = '1A-3A'  # MediaTek ECACOMB grammar (mtkca): components separated by '-'
        val = u.call('superconsole.radio', 'plan_whitelist', {'data': {'text': text, 'strict': True, 'expand': False, 'minul': 0, 'maxul': 2}})
        check('whitelist validate', err(val) is None and not (v(val) or {}).get('error'), json.dumps(v(val))[:160])
        r, e = submit(u, 'apply_whitelist', 'wl_build', {'text': text, 'strict': True, 'expand': False, 'minul': 0, 'maxul': 2, 'name': ''})
        j = wait_job(u, 'radio.whitelist_build', 180) if e is None else None
        check('whitelist build', e is None and j and j.get('outcome') not in (None, 'failed'), 'submit %s, job %s %s' % (
            e or 'ok', j and j.get('outcome'), (j or {}).get('detail', {}).get('message') or ''))
    if run('cellular'):
        # 7. APN profiles: save a test profile, read it back, then save the original list again.
        before = v(u.call('superconsole.cellular', 'get_profiles')) or {}
        keep = [x for x in before.get('profiles') or [] if x.get('id') != 'current'] if before.get('persisted') else []
        # With no saved profile (the network snapshot only) there is no list to save back (the
        # backend keeps 1-16), so the saved configuration file itself is restored afterwards.
        if not keep:
            u.shell('cp /etc/config/superconsole_cellular /tmp/superconsole-acceptance-cellular')
        test = {'id': 'acceptance', 'name': 'Acceptance test', 'apn': 'test.example', 'iptype': '3', 'roamingtype': '3', 'auth': '0', 'username': '', 'password': ''}
        r = u.call('superconsole.cellular', 'save_profiles', {'revision': before.get('revision'), 'profiles': keep + [test]})
        mid = v(u.call('superconsole.cellular', 'get_profiles')) or {}
        check('APN profile save', err(r) is None and any(x.get('id') == 'acceptance' and x.get('apn') == 'test.example' for x in mid.get('profiles') or []),
              str(err(r) or 'saved'))
        if keep:
            r = u.call('superconsole.cellular', 'save_profiles', {'revision': mid.get('revision'), 'profiles': keep})
        else:
            u.shell('cp /tmp/superconsole-acceptance-cellular /etc/config/superconsole_cellular && rm /tmp/superconsole-acceptance-cellular')
            r = (0, {'ok': True})
        after = v(u.call('superconsole.cellular', 'get_profiles')) or {}
        check('APN profile remove', err(r) is None and not any(x.get('id') == 'acceptance' for x in after.get('profiles') or []), str(err(r) or 'removed'))
        # 8. Roaming policy: set a policy and read it back. A managed policy is set to itself
        # (no change). An unmanaged one (no stored policy) is set to 'allowed', then the modem's
        # earlier mode is put back through the same method and the files the backend created
        # are removed, so the unit ends as it started.
        ro = v(u.call('superconsole.cellular', 'get_roaming')) or {}
        target = ro.get('policy') or 'allowed'
        created = ['/etc/config/superconsole_roaming', '/data/superconsole-cellular/roaming-previous.json',
                   '/data/superconsole-cellular/roaming.log', '/tmp/.uci/superconsole_roaming']
        absent = [p for p in created if u.shell('[ -e %s ] || echo absent' % p).strip() == 'absent'] if not ro.get('managed') else []
        r = u.call('superconsole.cellular', 'set_roaming', {'policy': target, 'confirmed': True})
        back = v(u.call('superconsole.cellular', 'get_roaming')) or {}
        check('roaming policy set', err(r) is None and back.get('policy') == target, '%s; %s' % (target, err(r) or json.dumps(v(r))[:120]))
        if not ro.get('managed') and err(r) is None:
            mode = (back.get('previous') or {}).get('mode')
            earlier = {3: 'blocked', 0: 'allowed'}.get(mode)
            rr = u.call('superconsole.cellular', 'set_roaming', {'policy': earlier, 'confirmed': True}) if earlier else (1, None)
            for p in absent:
                u.shell('rm -f %s' % p)
            again = v(u.call('superconsole.cellular', 'get_roaming')) or {}
            check('roaming restored', err(rr) is None and (v(rr) or {}).get('mode') == mode and not again.get('managed'),
                  'mode %s, unmanaged %s' % ((v(rr) or {}).get('mode'), not again.get('managed')))
    if run('at'):
        # 6. AT write: error verbosity to 2, then back to its earlier value.
        before = (v(u.call('superconsole.at', 'write', {'command': 'AT+CMEE?', 'allow_write': True})) or {}).get('response', '')
        old = ''.join(ch for ch in before.split('+CMEE:')[-1].split('OK')[0] if ch.isdigit()) or '1'
        w = v(u.call('superconsole.at', 'write', {'command': 'AT+CMEE=2', 'allow_write': True}))
        after = (v(u.call('superconsole.at', 'write', {'command': 'AT+CMEE?', 'allow_write': True})) or {}).get('response', '')
        check('AT write', w and 'OK' in w.get('response', '') and '+CMEE: 2' in after, 'was %s' % old)
        u.call('superconsole.at', 'write', {'command': 'AT+CMEE=%s' % old, 'allow_write': True})
        back = (v(u.call('superconsole.at', 'write', {'command': 'AT+CMEE?', 'allow_write': True})) or {}).get('response', '')
        check('AT write restored', '+CMEE: %s' % old in back)

    run('end')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--host', required=True)
    ap.add_argument('--ssh', required=True, help='command prefix that runs a shell command on the unit as root')
    ap.add_argument('--record', help='directory for the recorded replies')
    ap.add_argument('--writes', action='store_true', help='run the write round (owner approval)')
    ap.add_argument('--report', help='JSON report path')
    ap.add_argument('--only', help='comma list of write groups to run: mode,band,cells,scan,whitelist,at')
    a = ap.parse_args()
    u = Unit(a.host, a.ssh, a.record)
    u.open()
    try:
        cfg, status = reads(u)
        if a.writes and cfg:
            writes(u, cfg, status, set(a.only.split(',')) if a.only else None)
    finally:
        u.close()
    if a.report:
        Path(a.report).write_text(json.dumps(results, indent=1) + '\n')
    failed = [r for r in results if not r['ok']]
    print('%d checks, %d failed' % (len(results), len(failed)))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
