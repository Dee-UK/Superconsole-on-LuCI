#!/usr/bin/env python3
"""superconsole-jobs against real ubusd and rpcd built from the distribution's pinned sources
(no device). Runs as the unprivileged build user, so ubusd gets a test ACL for that user
(ubusd -A). Checks:
  - the daemon publishes superconsole.jobs and answers in the v3 envelope;
  - a UI session's user comes from rpcd's session object (session.get), never from the
    transport; sessions get public methods only; cancel follows the session user;
  - local executor calls are admitted by ubusd's stamped Unix user;
  - rpcd's session ACL (the uhttpd gate) grants the shipped read/write groups and never
    the executor methods;
  - deadline expiry from the daemon's own timer, announced on the superconsole.jobs event;
  - durability: after SIGKILL the restarted daemon has every job, a claimed job interrupted.
    jobs_ubus_test.py PREFIX UCODE UCODE_LIBDIR PRODUCT_ROOT
"""
import json, os, pwd, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path

prefix, ucode, libdir, root = Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4])
core = root / 'product/superconsole/core'
check_schema = __import__('runpy').run_path(str(root / 'product/superconsole/api/tests/run.py'))['check']
try:
    user = pwd.getpwuid(os.getuid()).pw_name
except KeyError:
    sys.exit('the test user needs a passwd entry (ubusd stamps callers by name); run under unshare -r')
env = dict(os.environ, LD_LIBRARY_PATH=f"{prefix}/lib:{libdir}:{os.environ.get('LD_LIBRARY_PATH', '')}")
n = 0
procs = []
def ok(cond, name):
    global n; n += 1
    if not cond:
        for p in procs:
            if p.poll() is not None:
                print(f'process {p.args[0]} exited {p.returncode}: {p.stderr.read()[-1500:]}', file=sys.stderr)
        sys.exit('FAIL ' + name)

d = Path(tempfile.mkdtemp(prefix='sc-jobs-ubus-'))
sock = str(d / 'ubus.sock')
(d / 'acl').mkdir()
(d / 'acl' / 'test.json').write_text(json.dumps({'user': user, 'access': {'*': {'methods': ['*']}},
    'publish': ['*'], 'subscribe': ['*'], 'send': ['*'], 'listen': ['*']}))
mods = d / 'mods' / 'superconsole'; mods.mkdir(parents=True)
for m in ('registry', 'journal', 'job-policy', 'jobs-service', 'jobs-ubus'):
    shutil.copy(core / f'lib/{m}.uc', mods / f'{m}.uc')
def start(args, **kw):
    p = subprocess.Popen(args, env=kw.pop('env', env), stdout=kw.pop('stdout', subprocess.DEVNULL),
                         stderr=subprocess.PIPE, text=True, **kw)
    procs.append(p); return p

def ubus(*args, timeout=10):
    r = subprocess.run([str(prefix / 'bin/ubus'), '-s', sock, '-t', '5', *args], env=env,
                       capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout, r.stderr

def call(obj, method, args=None):
    rc, out, err = ubus('call', obj, method, json.dumps(args or {}))
    if rc: sys.exit(f'ubus call {obj}.{method} failed ({rc}): {err}')
    return json.loads(out) if out.strip() else None

def wait_object(name, secs=10):
    end = time.time() + secs
    while time.time() < end:
        rc, out, _ = ubus('list', name)
        if rc == 0 and name in out.split(): return True
        time.sleep(0.1)
    return False

state = d / 'state'
def jobsd():
    e = dict(env, SUPERCONSOLE_JOBS_STATE=str(state), SUPERCONSOLE_UBUS_SOCKET=sock,
             SUPERCONSOLE_SYNC='/usr/bin/sync', SUPERCONSOLE_JOBS_EXECUTORS=user)
    p = start([ucode, '-L', f'{d}/mods/*.uc', '-L', f'{libdir}/*.so', str(core / 'service/superconsole-jobs.uc')], env=e)
    return p

replies = []
def jc(method, args=None):
    r = call('superconsole.jobs', method, args); replies.append(r); return r

try:
    ubusd = start([str(prefix / 'sbin/ubusd'), '-s', sock, '-A', str(d / 'acl')])
    for _ in range(50):
        if os.path.exists(sock): break
        time.sleep(0.1)
    rpcd = start([str(prefix / 'sbin/rpcd'), '-s', sock, '-t', '30'])
    ok(wait_object('session'), 'rpcd session object')
    daemon = jobsd()
    ok(wait_object('superconsole.jobs'), 'superconsole.jobs published')
    events_f = open(d / 'events.log', 'w')
    listener = start([str(prefix / 'bin/ubus'), '-s', sock, 'listen', 'superconsole.jobs'], stdout=events_f)
    time.sleep(0.5)

    def session(name):
        sid = call('session', 'create', {'timeout': 600})['ubus_rpc_session']
        call('session', 'set', {'ubus_rpc_session': sid, 'values': {'username': name}})
        return sid
    alice, bob = session('alice'), session('bob')

    ok(jc('list', {'ubus_rpc_session': alice})['ok'], 'session list')
    ok(jc('create', {'ubus_rpc_session': alice, 'kind': 'radio.cell_lock', 'resource': 'modem', 'executor': 'radiod',
                     'budget_s': 60, 'requester': 'alice'})['error']['code'] == 'permission_denied', 'session cannot create')
    c = jc('create', {'kind': 'radio.cell_lock', 'resource': 'modem', 'executor': 'radiod', 'budget_s': 60,
                      'plan': {'pci': 7}, 'requester': 'alice', 'idempotency_key': 'k1'})
    ok(c['ok'] and c['value']['job']['requester'] == 'alice', 'local executor creates for alice')
    jid = c['value']['job']['id']
    ok(jc('create', {'kind': 'radio.cell_lock', 'resource': 'modem', 'executor': 'radiod', 'budget_s': 60,
                     'plan': {'pci': 7}, 'requester': 'alice', 'idempotency_key': 'k1'})['value']['repeated'] is True,
       'idempotent repeat over ubus')
    ok(jc('get', {'ubus_rpc_session': alice, 'id': jid})['value']['job']['id'] == jid, 'session get')
    ok(jc('cancel', {'ubus_rpc_session': bob, 'id': jid})['error']['code'] == 'permission_denied',
       'other session user cannot cancel (rpcd runs as root; user comes from the session)')
    ok(jc('claim', {'id': jid, 'executor': 'radiod'})['value']['job']['state'] == 'running', 'executor claim')
    ok(jc('cancel', {'ubus_rpc_session': alice, 'id': jid})['value']['job']['state'] == 'cancel_requested', 'requester cancels')
    ok(jc('report', {'id': jid, 'executor': 'radiod', 'event': 'readback'})['value']['job']['state'] == 'verifying', 'readback')
    f = jc('report', {'id': jid, 'executor': 'radiod', 'event': 'executor_result', 'outcome': 'verified', 'detail': {'pci': 7}})
    ok(f['value']['job']['outcome'] == 'verified', 'result verified')

    # rpcd session ACL: what uhttpd lets a UI session reach. Shipped groups only.
    acls = {}
    for g in ('superconsole-read', 'superconsole-write'):
        a = json.loads((core / f'acl/{g}.json').read_text())[g]
        for scope in ('read', 'write'):
            for obj, meths in a.get(scope, {}).get('ubus', {}).items():
                acls.setdefault(obj, set()).update(meths)
    ok(acls.get('superconsole.jobs') == {'get', 'list', 'cancel'}, 'shipped ACL grants exactly get, list, cancel')
    call('session', 'grant', {'ubus_rpc_session': alice, 'scope': 'ubus',
                              'objects': [['superconsole.jobs', m] for m in sorted(acls['superconsole.jobs'])]})
    def access(m):
        return call('session', 'access', {'ubus_rpc_session': alice, 'scope': 'ubus',
                                          'object': 'superconsole.jobs', 'function': m})['access']
    ok(access('get') and access('list') and access('cancel'), 'granted public methods reachable')
    ok(not any(access(m) for m in ('create', 'claim', 'report')), 'executor methods unreachable through rpcd')

    # Deadline from the daemon's own timer.
    q = jc('create', {'kind': 'settings.restore', 'resource': 'settings', 'executor': 'core', 'budget_s': 1, 'requester': 'alice'})
    qid = q['value']['job']['id']
    end = time.time() + 6
    while time.time() < end and jc('get', {'id': qid})['value']['job']['state'] != 'finished':
        time.sleep(0.25)
    ok(jc('get', {'id': qid})['value']['job']['outcome'] == 'cancelled', 'deadline cancels queued job (daemon timer)')

    # Durability across SIGKILL: a claimed job becomes interrupted, history is kept.
    r = jc('create', {'kind': 'tls.apply', 'resource': 'tls', 'executor': 'core', 'budget_s': 600, 'requester': 'bob'})
    rid = r['value']['job']['id']
    jc('claim', {'id': rid, 'executor': 'core'})
    daemon.send_signal(signal.SIGKILL); daemon.wait(5)
    daemon = jobsd()
    ok(wait_object('superconsole.jobs'), 'daemon republished after restart')
    time.sleep(0.3)
    ok(jc('get', {'id': rid})['value']['job']['state'] == 'interrupted', 'claimed job interrupted after crash')
    ok(jc('get', {'id': jid})['value']['job']['outcome'] == 'verified', 'finished job survives restart')
    ok(len(jc('list', {'ubus_rpc_session': bob})['value']['jobs']) == 3, 'all jobs listed after restart')

    time.sleep(0.5)
    listener.terminate(); listener.wait(5); events_f.close()
    ev = []
    for line in (d / 'events.log').read_text().splitlines():
        line = line.strip()
        if line.startswith('{'):
            ev.append(json.loads(line).get('superconsole.jobs'))
    seen = [(e['id'], e['state']) for e in ev if e]
    ok((jid, 'queued') in seen and (jid, 'running') in seen and (jid, 'finished') in seen, 'state events for the radio job')
    ok((qid, 'finished') in seen, 'deadline expiry announced')
    ok(all(r['version'] == 3 and isinstance(r['request_id'], str) for r in replies), 'v3 envelopes over ubus')
    jobs = [r['value']['job'] for r in replies if r['ok'] and r['value'] and 'job' in r['value']]
    errs = [e for j in jobs for e in check_schema(j, 'registry.job.json')]
    ok(not errs, f'every job over ubus matches registry.job schema {errs[:2]}')
    print(json.dumps({'passed': True, 'checks': n, 'events': len(seen), 'device_access': False,
                      'ubusd': 'pinned source', 'rpcd': 'pinned source'}))
finally:
    for p in reversed(procs):
        if p.poll() is None:
            p.terminate()
            try: p.wait(3)
            except subprocess.TimeoutExpired: p.kill()
    shutil.rmtree(d, ignore_errors=True)
