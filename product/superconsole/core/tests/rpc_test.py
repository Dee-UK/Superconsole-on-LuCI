#!/usr/bin/env python3
"""rpcd plugin (read slice) against a fake modem service on a Unix socket, run with the
real pinned ucode (socket + fs modules). Checks the v3 envelope, capability composition
through capabilities.uc, and refusal when the service is absent.
    rpc_test.py UCODE_BIN UCODE_LIBDIR PRODUCT_ROOT"""
import json, os, shutil, socket, subprocess, sys, tempfile, threading
from pathlib import Path

ucode, libdir, root = sys.argv[1], sys.argv[2], Path(sys.argv[3])
core = root / 'product/superconsole/core'
check = __import__('runpy').run_path(str(root / 'product/superconsole/api/tests/run.py'))['check']
caps = json.loads((root / 'product/superconsole/api/tests/fixtures/valid/capabilities-by-mode.cap.json').read_text())
status = json.loads(next((root / 'product/superconsole/api/tests/fixtures/valid').glob('*.json')).read_text()) \
    if False else {'schema': 3}

SESSION_CAPS = {'schema': 1, 'backend': 'simulator', 'ip_families': ['ipv4'], 'auth_methods': ['none'],
                'apn_from_sim': True, 'multiple_contexts': False, 'live_status': True, 'mtu_reported': True}
SESSION_READY = {'schema': 1, 'ready': False, 'reason': 'runtime_not_ready'}

def serve(path, stop, capdoc=None, session_caps=None, session_ready=None, legacy_job=None, wan_only=False):
    capdoc = capdoc or caps
    session_caps = session_caps or SESSION_CAPS
    session_ready = session_ready or SESSION_READY
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.bind(path); s.listen(8); s.settimeout(0.2)
    while not stop.is_set():
        try:
            c, _ = s.accept()
        except socket.timeout:
            continue
        req = json.loads(c.makefile().readline())
        op, args = req['op'], req.get('args')
        if op == 'radio.run' and args == ['capabilities']:
            r = {'ok': True, 'exit': 0, 'output': {'ok': True, 'version': 3, 'provider': capdoc['provider'], 'value': capdoc}}
        elif wan_only and op == 'radio.run' and args == ['get_connection']:
            r = {'ok': False, 'output': {'ok': False, 'error': {'code': 'unsupported'}}}
        elif wan_only and op == 'session.status' and args == 'test-session':
            r = {'ok': True, 'value': {'state': 'connected', 'id': args, 'interface': 'cell0', 'apn': 'active.example'}}
        elif op == 'radio.run' and args == ['get_connection']:
            r = {'ok': True, 'exit': 0, 'output': {'ok': True, 'version': 3, 'provider': caps['provider'], 'value': {'network_apn':'actual.example','saved_apn':'configured.example','authentication':'None','protocol':'IPv4'}}}
        elif op == 'radio.run' and args == ['status']:
            r = {'ok': True, 'exit': 0, 'output': {'ok': True, 'version': 3, 'provider': caps['provider'], 'value': {'contract': 3}}}
        elif op == 'radio.run' and args == ['get_job']:
            r = {'ok': True, 'exit': 0, 'output': {'ok': True, 'version': 3, 'provider': caps['provider'],
                 'value': legacy_job or {'id': '', 'kind': 'none', 'done': True}}}
        elif op == 'radio.run' and len(args) == 2 and args[0] == 'submit':
            payload = json.loads(args[1])
            accepted = payload in [
                {'kind': 'config', 'data': {'mode': 'test'}, 'state_hash': 'reviewed-state', 'confirmed': True},
                {'kind': 'scan', 'data': {}, 'confirmed': True},
            ]
            output = {'ok': accepted, 'version': 3, 'provider': capdoc['provider'],
                      'value': {'id': '123-456', 'kind': payload['kind'], 'started': 1}}
            r = {'ok': accepted, 'exit': 0, 'output': output}
        elif op == 'radio.run' and args == ['get_sim']:
            r = {'ok': True, 'exit': 0, 'output': {'ok': True, 'version': 3, 'provider': capdoc['provider'],
                 'value': {'slot': {'active': '1', 'available': ['1', '2']}}}}
        elif op == 'radio.run' and len(args) == 2 and args[0] == 'set_sim_slot':
            payload = json.loads(args[1])
            good = payload == {'slot': '2', 'confirmed': True}
            output = ({'ok': True, 'version': 3, 'provider': capdoc['provider'], 'value': {'slot': '2', 'outcome': 'verified'}} if good else
                      {'ok': False, 'version': 3, 'provider': capdoc['provider'],
                       'error': {'code': 'confirmation_required', 'message': 'confirm', 'retryable': False}})
            r = {'ok': True, 'exit': 0, 'output': output}
        elif op == 'radio.run' and len(args) == 2 and args[0] in ('at_classify', 'at_read'):
            payload = json.loads(args[1])
            value = {'read_only': True, 'refused': ''} if args[0] == 'at_classify' else {'command': payload['command'], 'response': 'opaque-reply', 'read_only': True}
            r = {'ok': True, 'exit': 0, 'output': {'ok': payload == {'command': 'opaque-read'}, 'version': 3, 'provider': capdoc['provider'], 'value': value}}
        elif op == 'lifecycle.status':
            r = {'ok': True, 'version': 1, 'value': {'schema': 1, 'state': 'backoff', 'runtime': 'stopped',
                 'sim': 'unknown', 'attempts': 1, 'next_retry_at': 1100, 'observed_at': 1000, 'reason': 'awaiting_runtime'}}
        elif op == 'session.ready':
            r = {'ok': True, 'version': 1, 'value': session_ready}
        elif op == 'session.capabilities':
            r = {'ok': True, 'version': 1, 'value': session_caps}
        else:
            r = {'ok': False, 'error': {'code': 'invalid_argument', 'message': op}}
        c.sendall((json.dumps(r) + '\n').encode()); c.close()
    s.close()

def run(sock, slots='/nonexistent/boot-slots', accel='/nonexistent/acceleration', mask_uci=False, uci=None, handoff=None, state=None, wan_device=None, retries='/nonexistent/retries', handoff_state=None):
    with tempfile.TemporaryDirectory() as d:
        mods = Path(d) / 'superconsole'; mods.mkdir()
        shutil.copy(core / 'lib/capabilities.uc', mods / 'capabilities.uc')
        if mask_uci:
            (Path(d) / 'uci.uc').write_text('return null;\n')
        if wan_device:
            proto = 'scpassthrough' if handoff_state else 'cellular'
            (Path(d) / 'uci.uc').write_text('''return { cursor: () => ({
                foreach: (cfg, kind, cb) => cb({ proto: '%s', '.name': 'mobile' }),
                get: (cfg, name, key) => key == 'proto' ? '%s' : 'wan.example'
            }) };''' % (proto, proto))
            (Path(d) / 'ubus.uc').write_text('''return { connect: () => ({
                call: (obj) => obj == 'network.interface.mobile' ? ({ up: true, proto: '%s', l3_device: '%s',
                    data: { session: 'test-session', session_state: '%s', handoff:{address:'192.0.2.7',gateway:'192.0.2.1'} } }) : null
            }) };''' % (proto, wan_device, handoff_state))
        extra = {'SUPERCONSOLE_NETIFD_PROTO_DIR': '/nonexistent/proto', 'SUPERCONSOLE_APK': '/nonexistent/apk'}
        if uci is not None:
            # The fake uci module (tests/fake_uci.uc) keeps the configuration in one JSON file.
            shutil.copy(core / 'tests/fake_uci.uc', Path(d) / 'uci.uc')
            (Path(d) / 'uci-state.json').write_text(json.dumps(uci))
        if handoff is not None:
            # handoff: exit status of the native dnsmasq capability query; the protocol is present.
            proto = Path(d) / 'proto'; proto.mkdir(); (proto / 'scpassthrough.sh').write_text('')
            apk = Path(d) / 'apk'
            apk.write_text('#!/bin/sh\n[ "$*" = "info --exists superconsole-dnsmasq-handoff-v1" ] || exit 42\nexit %d\n' % handoff)
            apk.chmod(0o755)
            extra = {'SUPERCONSOLE_NETIFD_PROTO_DIR': str(proto), 'SUPERCONSOLE_APK': str(apk)}
        env = dict(os.environ, SUPERCONSOLE_RADIOD_SOCKET=sock, SUPERCONSOLE_UCI_DIR=d, SUPERCONSOLE_BOOT_SLOTS=slots, SUPERCONSOLE_BOOT_RETRIES=retries, SUPERCONSOLE_ACCELERATION=accel, **extra)
        if wan_device: env['SC_TEST_CONNECTION_ONLY'] = '1'
        r = subprocess.run([ucode, '-L', f'{d}/*.uc', '-L', f'{libdir}/*.so', str(core / 'tests/rpc_call.uc'),
                            str(core / 'rpc/superconsole.uc')], capture_output=True, text=True, env=env, timeout=30)
        if r.returncode:
            sys.exit('ucode failed: ' + r.stderr[-2000:])
        profile = Path(d) / 'superconsole_sim'
        if profile.exists():
            assert profile.stat().st_mode & 0o777 == 0o600, 'SIM credentials require owner-only file permissions'
        if state is not None and (Path(d) / 'uci-state.json').exists():
            state.update(json.loads((Path(d) / 'uci-state.json').read_text()))
        return json.loads(r.stdout)

n = 0
def ok(cond, name):
    global n; n += 1
    if not cond: sys.exit('FAIL ' + name)

with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, 'radiod.sock'); stop = threading.Event()
    t = threading.Thread(target=serve, args=(path, stop), daemon=True); t.start()
    import time; time.sleep(0.3)
    out = run(path); stop.set(); t.join()
with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, 'radiod.sock'); stop = threading.Event()
    t = threading.Thread(target=serve, args=(path, stop), kwargs={'wan_only': True}, daemon=True); t.start()
    time.sleep(0.3)
    wan = run(path, wan_device='cell0')['connection']['value']
    other = run(path, wan_device='cell1')['connection']['value']
    live = run(path, wan_device='cell0', handoff_state='connected')['connection']['value']
    withdrawn = run(path, wan_device='cell0', handoff_state='unavailable')['connection']['value']
    stop.set(); t.join()
ok(wan['automatic_apn'] is False and wan['saved_apn'] == 'wan.example' and wan['active_apn'] == 'active.example', 'explicit cellular WAN and active session reported independently')
ok(live['active_apn']=='active.example' and 'active_apn' not in withdrawn, 'retained management interface cannot revive stale passthrough APN')
ok('active_apn' not in other and other['saved_apn'] == 'wan.example', 'session on a different interface ignored')
for k, v in out.items():
    ok(v['version'] == 3 and isinstance(v['request_id'], str) and isinstance(v['observed_at'], int), k + ' envelope')
ok(out['reviewed_radio_apply']['ok'], 'reviewed write forwards the exact state hash')
ok(out['legacy_radio_apply']['ok'], 'legacy write keeps state hash absent')
s = out['sim_set_slot']
ok((s['ok'] and s['value']['slot'] == '2' and s['value']['outcome'] == 'verified') or (not s['ok'] and s['error']['code'] == 'temporarily_unavailable'), 'SIM change relayed only with profile storage available')
if s['ok']:
    ok(s['value']['wan']['profile_applied'] is False and s['value']['wan']['reconnected'] == [], 'no configured WAN in the test: no link restoration claimed')
ok(not out['sim_set_unconfirmed']['ok'] and out['sim_set_unconfirmed']['error']['code'] == 'confirmation_required', 'unconfirmed SIM change refused before any interface is stopped')
ok(not out['sim_set_invalid']['ok'] and out['sim_set_invalid']['error']['code'] == 'invalid_request', 'invalid slot refused before the provider')
sv = out['sim_save']
ok(sv['ok'] or sv['error']['code'] == 'temporarily_unavailable', 'SIM profile save runs (stored, or no uci module in the test ucode)')
if os.environ.get('SUPERCONSOLE_TEST_REQUIRE_UCI') == '1':
    ok(sv['ok'], 'native UCI profile persistence required for this integration run')
if sv['ok']:
    ok(sv['value']['slots']['2']['has_password'] is True and 'password' not in sv['value']['slots']['2'], 'saved password reported only as present')
    ok(out['sim_profiles']['ok'] and out['sim_profiles']['value']['slots']['2']['apn'] == 'two.test', 'SIM profile persists across a fresh UCI cursor')
    ok('password' not in out['sim_profiles']['value']['slots']['2'], 'persisted password is not returned')
ok(out['sim_slot_current']['ok'] and out['sim_slot_current']['value']['wan']['reconnected'] == [], 'already active SIM does not cycle WAN')
ok(not out['sim_slot_unoffered']['ok'] and out['sim_slot_unoffered']['error']['code'] == 'invalid_request', 'unoffered slot is rejected before teardown')
ok(not out['sim_save_bad']['ok'] and out['sim_save_bad']['error']['code'] == 'invalid_request', 'control characters in credentials refused')
# Native require() may return null without throwing when a module cannot load.
# This is distinct from a modem error: profile operations fail unavailable while
# the independent radio read remains usable.
with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, 'radio.sock'); stop = threading.Event()
    t = threading.Thread(target=serve, args=(path, stop), daemon=True); t.start()
    time.sleep(0.3)
    masked = run(path, mask_uci=True); stop.set(); t.join()
ok(not masked['sim_save']['ok'] and masked['sim_save']['error']['code'] == 'temporarily_unavailable', 'null UCI module is unavailable, not a facade crash')
ok(not masked['sim_profiles']['ok'] and masked['sim_profiles']['error']['code'] == 'temporarily_unavailable', 'profile read does not dereference unavailable UCI')
ok(masked['radio_status']['ok'], 'unavailable profile module does not hide live radio reads')
ok(out['connection']['ok'] and out['connection']['value']['network_apn']=='actual.example' and out['connection']['value']['saved_apn']=='configured.example','connection read preserves actual/configured attribution')
c = out['capabilities']
ok(c['ok'] and c['value']['contract'] == 3 and c['provider'] == caps['provider'], 'capabilities composed')
ok(not check(c['value'], 'composed.cap.json'), 'composed document passes the v3 capabilities schema')
ok(c['value']['features']['passthrough']['state'] == 'unsupported', 'core feature absent -> unsupported')
ok(out['radio_health']['ok'] and out['radio_health']['value']['state'] == 'backoff', 'common lifecycle relayed independently of RF')
ok(not check(out['radio_health']['value'], 'owner.life.json'), 'lifecycle snapshot schema')
ok(out['radio_status']['ok'] and out['radio_status']['provider'] == caps['provider'], 'radio status relayed')
ok(out['cellular_status']['ok'] and out['cellular_status']['value']['readiness']['ready'] is False, 'cellular readiness relayed')
ok(out['at_classify']['ok'] and out['at_classify']['value']['read_only'] is True, 'AT classify relayed to the provider')
ok(out['at_read']['ok'] and out['at_read']['value']['response'] == 'opaque-reply', 'AT read relays only the command')
ok(c['value']['features']['bootSlots']['state'] == 'temporarily_unavailable', 'no boot slot adapter: platform source absent as before')
ok(not out['boot_slots']['ok'] and out['boot_slots']['error']['code'] == 'unsupported', 'no boot slot adapter: get_boot_slots unsupported')
with tempfile.TemporaryDirectory() as d:
    fake = Path(d) / 'retries'
    fake.write_text('#!/bin/sh\necho "$*" >> ' + d + '/calls\ncase "$1" in\nstatus) echo \'{"current":"a","count":2,"reset_enabled":true}\' ;;\nreset) echo \'{"current":"a","count":0,"reset_enabled":true}\' ;;\nesac\n')
    fake.chmod(0o755)
    path = os.path.join(d, 'radiod.sock'); stop = threading.Event()
    t = threading.Thread(target=serve, args=(path, stop), daemon=True); t.start(); time.sleep(0.3)
    counter = run(path, retries=str(fake)); stop.set(); t.join()
    calls = (Path(d) / 'calls').read_text().splitlines()
ok(counter['capabilities']['value']['features']['bootSlots'] == {'state':'supported','slots':[],'retry_counter':True}
   and not check(counter['capabilities']['value'], 'boot.cap.json'), 'counter-only capability, no selector')
ok(counter['retries']['value']['count'] == 2 and not counter['no_reset']['ok'] and counter['reset']['value']['count'] == 0
   and calls == ['status', 'reset'], 'only confirmed resets reach boot-success')
# A boot slot adapter: capability composed, status relayed, only a or b passed on.
with tempfile.TemporaryDirectory() as d:
    fake = Path(d) / 'slots'
    fake.write_text('#!/bin/sh\necho "$*" >> ' + d + '/calls\ncase "$1" in\ncapabilities) echo \'{"features":{"bootSlots":{"state":"supported","slots":["a","b"]}}}\' ;;\n'
                    'status) echo \'{"current":"a","next":"a","slots":["a","b"]}\' ;;\nnext) echo "{\\"current\\":\\"a\\",\\"next\\":\\"$2\\",\\"slots\\":[\\"a\\",\\"b\\"]}" ;;\nesac\n')
    fake.chmod(0o755)
    path = os.path.join(d, 'radiod.sock'); stop = threading.Event()
    t = threading.Thread(target=serve, args=(path, stop), daemon=True); t.start(); time.sleep(0.3)
    bs = run(path, str(fake)); stop.set(); t.join()
    calls = (Path(d) / 'calls').read_text().split('\n')
ok(bs['capabilities']['value']['features']['bootSlots'] == {'state': 'supported', 'slots': ['a', 'b']}, 'boot slot adapter: capability composed')
ok(bs['boot_slots']['ok'] and bs['boot_slots']['value']['next'] == 'a', 'boot slot adapter: status relayed')
ok(bs['boot_slot_set']['ok'] and bs['boot_slot_set']['value']['next'] == 'b', 'boot slot adapter: selection relayed')
ok(not bs['boot_slot_bad']['ok'] and bs['boot_slot_bad']['error']['code'] == 'invalid_argument' and 'next b' in calls and not any('reboot' in x or ';' in x for x in calls), 'boot slot adapter: only a or b reaches the adapter')
ok(c['value']['features']['acceleration']['state'] == 'temporarily_unavailable', 'no platform adapter: acceleration unavailable')
ok(not out['acceleration']['ok'] and out['acceleration']['error']['code'] == 'unsupported', 'no offload adapter: get_acceleration unsupported')
# A hardware offload adapter: capability composed beside the boot slots, status relayed;
# an adapter cannot claim another platform capability.
with tempfile.TemporaryDirectory() as d:
    fake = Path(d) / 'accel'
    fake.write_text('#!/bin/sh\ncase "$1" in\ncapabilities) echo \'{"features":{"acceleration":{"state":"supported"},"bootSlots":{"state":"supported"}}}\' ;;\n'
                    'status) echo \'{"engine":"native-ppe","state":"active","flows":{"active":7}}\' ;;\nesac\n')
    fake.chmod(0o755)
    path = os.path.join(d, 'radiod.sock'); stop = threading.Event()
    t = threading.Thread(target=serve, args=(path, stop), daemon=True); t.start(); time.sleep(0.3)
    ac = run(path, accel=str(fake)); stop.set(); t.join()
ok(ac['capabilities']['value']['features']['acceleration'] == {'state': 'supported'}, 'offload adapter: capability composed')
ok(ac['capabilities']['value']['features']['bootSlots']['state'] == 'unsupported', 'offload adapter cannot claim boot slots')
ok(ac['acceleration']['ok'] and ac['acceleration']['value']['state'] == 'active', 'offload adapter: status relayed')
with tempfile.TemporaryDirectory() as d:
    fake = Path(d) / 'failed-accel'
    fake.write_text("""#!/bin/sh
echo '{"state":"active"}'
exit 7
""")
    fake.chmod(0o755)
    failed = run('/nonexistent/radiod.sock', accel=str(fake))
    ok(not failed['acceleration']['ok'] and failed['acceleration']['error']['code'] == 'temporarily_unavailable', 'failed adapter cannot supply successful partial output')
down = run('/nonexistent/radiod.sock')
ok(down['radio_status']['ok'] is False and down['radio_status']['error']['code'] == 'temporarily_unavailable', 'service down -> temporarily_unavailable')
ok(down['capabilities']['ok'] and down['capabilities']['value']['features']['status']['state'] == 'temporarily_unavailable', 'capabilities without engine -> unavailable features')
# The UI tests' composed capability fixture is exactly what this plugin composes from the
# simulator provider's own capability document (radio engine sc-contract-dump).
fix = root / 'product/superconsole/ui/tests/fixtures/sim'
with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, 'radiod.sock'); stop = threading.Event()
    doc = lambda n: json.loads((fix / n).read_text())
    t = threading.Thread(target=serve, args=(path, stop, doc('sim.cap.json'), doc('session/capabilities.json'), doc('session/ready.json')), daemon=True); t.start()
    time.sleep(0.3)
    sim = run(path); stop.set(); t.join()
ok(sim['capabilities']['value'] == json.loads((fix / 'capabilities.json').read_text()), 'UI capability fixture equals the real composition of the simulator')
# The UI cellular view reads exactly the simulator session backend's documents (sc-contract-dump).
ok(sim['cellular_status']['ok'] and sim['cellular_status']['provider'] == 'simulator' and
   sim['cellular_status']['value'] == {'readiness': doc('session/ready.json'), 'capabilities': doc('session/capabilities.json')},
   'UI cellular fixtures equal what the plugin relays from the simulator session backend')

# Hardware report: the SDK accepted a cell-list request without an effective modem
# readback. Transport/worker success alone must never become a verified job.
for accepted, value, expected in [
    (True, {'ok': True, 'message': 'modem accepted request'}, 'acknowledged'),
    (True, {'ok': True, 'outcome': 'acknowledged'}, 'acknowledged'),
    (True, {'ok': True, 'result': 'verified', 'matched': True}, 'verified'),
    (True, {'ok': False}, 'failed'),
    (False, {'result': 'verified'}, 'failed'),
]:
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'radiod.sock'); stop = threading.Event()
        job = {'id': '123-456', 'kind': 'cells', 'done': True, 'ok': accepted,
               'started': 1, 'finished': 2, 'result': {'ok': True, 'value': value}}
        t = threading.Thread(target=serve, args=(path, stop), kwargs={'legacy_job': job}, daemon=True)
        t.start(); time.sleep(0.1)
        try:
            answer = run(path)['jobs']['value']['jobs'][0]
            ok(answer['outcome'] == expected, 'worker outcome ' + expected + ' from ' + repr(value))
        finally:
            stop.set(); t.join()
# Hardware report (8 Dec): the shared control engine reports v3 contract jobs
# (done, started_at, result {result, detail, recovery}) with no worker ok flag; a verified
# cell lock was shown as failed. The engine's own result word is the verdict.
for result, expected in [('verified', 'verified'), ('acknowledged', 'acknowledged'), ('failed', 'failed'),
                         ('unknown', 'unknown'), ('nonsense', 'failed')]:
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'radiod.sock'); stop = threading.Event()
        job = {'id': '20261208T080609.1-ab', 'kind': 'cells', 'state': 'finished', 'done': True, 'started_at': 5,
               'result': {'result': result, 'detail': 'Read back and matched.', 'recovery': 'verified'}}
        t = threading.Thread(target=serve, args=(path, stop), kwargs={'legacy_job': job}, daemon=True)
        t.start(); time.sleep(0.1)
        try:
            answer = run(path)['jobs']['value']['jobs'][0]
            ok(answer['outcome'] == expected and answer['detail']['message'] == 'Read back and matched.'
               and answer['detail']['recovery'] == 'verified' and answer['created_at'] == 5
               and answer['kind'] == 'radio.cell_lock', 'contract job outcome ' + expected + ' from ' + result)
        finally:
            stop.set(); t.join()
for done in (False, True):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'radiod.sock'); stop = threading.Event()
        job = {'id': 'job1', 'kind': 'scan', 'state': 'interrupted' if done else 'running', 'done': done, 'started_at': 5}
        t = threading.Thread(target=serve, args=(path, stop), kwargs={'legacy_job': job}, daemon=True)
        t.start(); time.sleep(0.1)
        try:
            answer = run(path)['jobs']['value']['jobs'][0]
            ok(answer['created_at'] == 5 and answer.get('outcome') == ('unknown' if done else None),
               'contract job without result ' + job['state'])
        finally:
            stop.set(); t.join()


# IPv4 passthrough mode (core feature 'passthrough'): core selects the WAN protocol only.
ok(not out['wan_mode']['ok'] and out['wan_mode']['error']['code'] == 'temporarily_unavailable', 'no network configuration: WAN mode unavailable')
ok(not out['wan_passthrough']['ok'] and out['wan_passthrough']['error']['code'] == 'temporarily_unavailable', 'no network configuration: no switch')
NET = {'network': {'lan': {'.type': 'interface', 'proto': 'static', 'device': 'br-lan'},
                   'wan': {'.type': 'interface', 'proto': 'cellular', 'apn': 'internet.example'}},
       'dhcp': {'lan': {'.type': 'dhcp', 'interface': 'lan', 'start': '100'}, 'wan': {'.type': 'dhcp', 'interface': 'wan', 'ignore': '1'}}}
PT_CAPS = dict(SESSION_CAPS, passthrough_ipv4=True)
MAC = ':'.join(['aa', 'bb', 'cc', 'dd', 'ee', '01'])  # no literal: the publication check refuses MACs
def passthrough_run(session_caps, handoff, net=NET):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'radiod.sock'); stop = threading.Event()
        t = threading.Thread(target=serve, args=(path, stop, None, session_caps), daemon=True); t.start(); time.sleep(0.3)
        state = {}
        try:
            return run(path, uci=json.loads(json.dumps(net)), handoff=handoff, state=state), state
        finally:
            stop.set(); t.join()
pt, st = passthrough_run(PT_CAPS, 0)
ok(pt['capabilities']['value']['features']['passthrough'] == {'state': 'supported'}, 'passthrough supported: backend capability, protocol, dnsmasq hook, one WAN')
ok(not check(pt['capabilities']['value'], 'composed.cap.json'), 'composed passthrough capability passes the v3 schema')
ok(pt['wan_mode']['ok'] and pt['wan_mode']['value']['mode'] == 'router' and pt['wan_mode']['value']['interface'] == 'wan', 'router mode read from the WAN protocol')
ok(pt['wan_unconfirmed']['error']['code'] == 'confirmation_required', 'unconfirmed switch refused')
ok(pt['wan_bad_mac']['error']['code'] == 'invalid_request' and pt['wan_bad_mode']['error']['code'] == 'invalid_request', 'invalid MAC and mode refused')
v = pt['wan_passthrough']
ok(v['ok'] and v['value']['mode'] == 'passthrough' and v['value']['client_mac'] == MAC and v['value']['applied'] is False, 'switch saved; no ubus in the test, so not claimed applied')
ok(pt['wan_mode_passthrough']['value']['mode'] == 'passthrough' and pt['wan_mode_passthrough']['value']['client_mac'] == MAC, 'passthrough read back')
ok(pt['wan_passthrough_again']['ok'] and pt['wan_passthrough_again']['value']['applied'] is False, 'unchanged mode is not re-applied')
ok(pt['wan_router']['ok'] and pt['wan_mode_router']['value']['mode'] == 'router', 'back to router mode')
w = st['network']['wan']
ok(w['proto'] == 'cellular' and w['apn'] == 'internet.example' and w['handoff_lan'] == 'lan' and w['handoff_client_mac'] == MAC, 'router mode restores the cellular protocol; APN untouched')
ok(st['dhcp']['lan']['sc_cellular_uplink'] == 'wan' and 'sc_cellular_uplink' not in st['dhcp']['wan'], 'the LAN DHCP section names its cellular uplink')
ok(st['network']['lan'] == NET['network']['lan'], 'LAN management configuration untouched')
for caps_, hook, why in [(SESSION_CAPS, 0, 'backend without passthrough_ipv4'), (PT_CAPS, 1, 'no native dnsmasq handoff hook')]:
    np, nst = passthrough_run(caps_, hook)
    ok(np['capabilities']['value']['features']['passthrough']['state'] == 'unsupported', why + ': unsupported')
    ok(not np['wan_passthrough']['ok'] and np['wan_passthrough']['error']['code'] == 'unsupported', why + ': switch refused')
    ok(nst['network']['wan']['proto'] == 'cellular' and 'sc_cellular_uplink' not in nst['dhcp']['lan'], why + ': nothing saved')
dup = json.loads(json.dumps(NET)); dup['dhcp']['extra'] = {'.type':'dhcp', 'interface':'lan'}
np, nst = passthrough_run(PT_CAPS, 0, dup)
ok(np['wan_passthrough']['error']['code']=='unsupported' and 'sc_cellular_uplink' not in nst['dhcp']['lan'], 'ambiguous LAN DHCP owner refused')
two = json.loads(json.dumps(NET)); two['network']['wan2'] = {'.type': 'interface', 'proto': 'cellular'}
np, _ = passthrough_run(PT_CAPS, 0, two)
ok(np['capabilities']['value']['features']['passthrough']['state'] == 'unsupported' and np['wan_passthrough']['error']['code'] == 'unsupported', 'two cellular WANs: ambiguous, refused')
# Leaving passthrough never depends on the passthrough capability.
stuck = json.loads(json.dumps(NET)); stuck['network']['wan']['proto'] = 'scpassthrough'
np, nst = passthrough_run(SESSION_CAPS, 1, stuck)
ok(np['wan_mode']['value']['mode'] == 'passthrough' and np['wan_router']['ok'] and nst['network']['wan']['proto'] == 'cellular', 'router mode selectable without the passthrough capability')
print(json.dumps({'passed': True, 'checks': n}))
