"""Actual protocol rejects an unpatched DHCP component before bearer changes."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'feed/superconsole-cellular-netifd/files/lib/netifd/proto/scpassthrough.sh'


class ComponentAdmission(unittest.TestCase):
    def test_capability_query_uses_installed_native_provider(self):
        for result in ('0', '1'):
            with self.subTest(result=result):
                r = subprocess.run(['sh', '-c', '''
INCLUDE_ONLY=1; . "$SCRIPT"
apk() { [ "$*" = 'info --exists superconsole-dnsmasq-handoff-v1' ] || exit 42; return "$RESULT"; }
sc_handoff_dhcp_capable
'''], env=dict(os.environ, SCRIPT=str(SCRIPT), RESULT=result), capture_output=True)
                self.assertEqual(r.returncode, int(result))

    def test_missing_component_cannot_allocate_state_or_change_bearer(self):
        with tempfile.TemporaryDirectory(prefix='handoff-component-') as td:
            r = subprocess.run(['sh', '-c', '''
INCLUDE_ONLY=1; . "$SCRIPT"
STATE="$TEST_ROOT/state"; SC_HANDOFF="$TEST_ROOT/handoff"
apk() { return 1; }
proto_notify_error() { printf '%s\\n' "$2"; }
proto_setup_failed() { printf '%s\\n' failed; }
sc_handoff_setup() { printf '%s\\n' unsafe-activation; exit 43; }
proto_scpassthrough_setup wan; result=$?
[ "$result" = 1 ] && [ ! -e "$STATE" ] && [ ! -e "$SC_HANDOFF" ]
'''], env=dict(os.environ, SCRIPT=str(SCRIPT), TEST_ROOT=td), capture_output=True, text=True)
            self.assertEqual(r.returncode, 0)
            self.assertEqual(r.stdout.splitlines(), ['HANDOFF_DHCP_UNAVAILABLE', 'failed'])


PROTO = SCRIPT.parent
STUBS = Path(__file__).resolve().parent / 'handoff-stubs.sh'


def sh(body, **env):
    """Run body after the handler and stubs; return (result, recorded calls)."""
    with tempfile.TemporaryDirectory(prefix='handoff-') as td:
        # Redirect fw4's absolute paths in the test copy, including nested protocol loads.
        script = Path(td, SCRIPT.name)
        script.write_text(SCRIPT.read_text().replace('/var/run/', td + '/'))
        if 'SC_PASSTHROUGH_PROTO' in env:
            env['SC_PASSTHROUGH_PROTO'] = str(script)
        r = subprocess.run(['sh', '-c', 'INCLUDE_ONLY=1; . "$SCRIPT"; . "$STUBS"\n' + body],
                           env=dict(os.environ, SCRIPT=str(script), STUBS=str(STUBS),
                                    TEST_ROOT=td, **env),
                           capture_output=True, text=True)
        calls = Path(td, 'calls')
        return r, calls.read_text() if calls.exists() else ''


class BridgeRules(unittest.TestCase):
    """ER701 trial, 14 Dec 2026: the kernel rejected meta ibrname, and the
    rejected include stopped every fw4 reload, router mode included."""

    def test_supported_rule_has_no_bridge_name_match(self):
        r, calls = sh('mkdir -p "$SC_HANDOFF"\n'
                      'sc_handoff_write_rules wwan0 br-lan 192.0.2.10 "$MAC" || exit 9\n'
                      'cat "$SC_HANDOFF/bridge.nft"', NFT_PAYLOAD='1')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('meta pkttype broadcast ip saddr 192.0.2.10 ether daddr set', r.stdout)
        self.assertNotIn('ibrname', r.stdout)
        self.assertIn('nft -c -f', calls)

    def test_rule_the_kernel_rejects_is_omitted(self):
        r, calls = sh('mkdir -p "$SC_HANDOFF"\n'
                      'sc_handoff_write_rules wwan0 br-lan 192.0.2.10 "$MAC" || exit 9\n'
                      'cat "$SC_HANDOFF/bridge.nft"', NFT_PAYLOAD='0')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('chain prerouting', r.stdout)
        self.assertNotIn('ether daddr set', r.stdout)
        self.assertIn('broadcast redirect not supported', calls)

    def test_withdrawn_rules_skip_the_kernel_check(self):
        r, calls = sh('mkdir -p "$SC_HANDOFF"\nsc_handoff_write_rules wwan0 br-lan "" "$MAC"')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn('nft -c', calls)


class Cleanup(unittest.TestCase):
    def test_session_the_owner_no_longer_has_is_released(self):
        r, calls = sh('stale; sc_handoff_cleanup wan; echo rc=$?; [ -e "$SC_HANDOFF" ] || echo gone',
                      DOWN_ERROR='not_found')
        self.assertIn('rc=0', r.stdout, r.stderr)
        self.assertIn('gone', r.stdout)
        self.assertIn('fw4 reload', calls)

    STATUS = ('json_get_var() { local v; v=$(printf "%s" "$J" | sed -n "s/.*\\"$1\\":\\"\\([^\\"]*\\)\\".*/\\1/p"); '
              'eval "$2=\\$v"; [ -n "$v" ]; }\n')

    def test_unconfirmed_release_of_a_connected_session_keeps_the_boundary(self):
        r, calls = sh(self.STATUS + 'cellular_status() { J=\'{"state":"connected"}\'; }\n'
                      'stale; sc_handoff_cleanup wan; echo rc=$?; [ -f "$SC_HANDOFF/input.nft" ] && echo kept',
                      DOWN_ERROR='modem_failure')
        self.assertIn('rc=1', r.stdout, r.stderr)
        self.assertIn('kept', r.stdout)
        self.assertNotIn('fw4 reload', calls)

    def test_refused_release_of_a_lost_session_is_released(self):
        # Observed 16 Dec: after a band change disconnect and observe both fail, and the kept
        # boundary blocked every later setup.
        for status in ('cellular_status() { return 1; }',
                       'cellular_status() { J=\'{"state":"disconnected"}\'; }'):
            with self.subTest(status=status):
                r, calls = sh(self.STATUS + status + '\n'
                              'stale; sc_handoff_cleanup wan; echo rc=$?; [ -e "$SC_HANDOFF" ] || echo gone',
                              DOWN_ERROR='modem_failure')
                self.assertIn('rc=0', r.stdout, r.stderr)
                self.assertIn('gone', r.stdout)
                self.assertIn('treated as released', calls)

    def test_superseded_handoff_is_removed_without_a_release(self):
        r, calls = sh('stale; sc_handoff_cleanup wan superseded; echo rc=$?; [ -e "$SC_HANDOFF" ] || echo gone',
                      DOWN_ERROR='modem_failure')
        self.assertIn('rc=0', r.stdout, r.stderr)
        self.assertIn('gone', r.stdout)
        self.assertNotIn('radiod', calls)
        self.assertIn('fw4 reload', calls)

    def test_router_mode_supersedes_only_its_own_interface(self):
        r, calls = sh('''
. "$CELLULAR"; . "$STUBS"
stale; echo wan2 > "$SC_HANDOFF/interface"
cellular_handoff_supersede wan; [ -f "$SC_HANDOFF/input.nft" ] && echo other-kept
echo wan > "$SC_HANDOFF/interface"
cellular_handoff_supersede wan; echo rc=$?; [ -e "$SC_HANDOFF" ] || echo gone
''', DOWN_ERROR='modem_failure', CELLULAR=str(PROTO / 'cellular.sh'),
            SC_PASSTHROUGH_PROTO=str(SCRIPT))
        self.assertIn('other-kept', r.stdout, r.stderr)
        self.assertIn('rc=0', r.stdout)
        self.assertIn('gone', r.stdout)
        self.assertNotIn('radiod', calls)


class Backoff(unittest.TestCase):
    """A failed handoff releases its session; an immediate netifd retry would
    loop the modem through connect and release every second."""

    def run_setup(self, result):
        return sh(f'''
apk() {{ return 0; }}
cellular_backoff() {{ echo "backoff $*" >> "$CALLS"; }}
proto_setup_failed() {{ echo "setup_failed $1" >> "$CALLS"; }}
sc_handoff_start_locked() {{ return {result}; }}
proto_scpassthrough_setup wan; echo rc=$?
''')

    def test_failed_handoff_backs_off_before_retry(self):
        r, calls = self.run_setup(1)
        self.assertIn('rc=1', r.stdout, r.stderr)
        self.assertEqual(calls.splitlines(), ['backoff wan handoff_setup_failed', 'setup_failed wan'])

    def test_activation_error_is_not_backed_off_twice(self):
        r, calls = self.run_setup(3)
        self.assertEqual(calls.splitlines(), ['setup_failed wan'])

    def test_success_needs_no_retry(self):
        r, calls = self.run_setup(0)
        self.assertIn('rc=0', r.stdout, r.stderr)
        self.assertEqual(calls, '')


MONITOR = Path(__file__).resolve().parents[1] / 'feed/superconsole-cellular-netifd/files/usr/libexec/cellular-handoff-monitor'


def monitor(results, polls='3'):
    """Run the handoff monitor with its includes replaced by stubs; reconcile returns the
    given results in turn (then 0 forever). Returns (exit code, recorded calls)."""
    body = ''.join(l for l in MONITOR.read_text().splitlines(True) if not l.startswith('. /'))
    stubs = """
sleep() { :; }
logger() { shift 2; echo "log $*"; }
cellular_lifecycle_lost() { return 1; }
sc_handoff_withdraw() { echo withdraw; }
proto_setup_failed() { echo "setup_failed $1"; }
n=0
sc_handoff_reconcile() {
	n=$((n+1)); echo "reconcile $n"
	set -- $RESULTS; i=1; for r; do [ "$i" = "$n" ] && return "$r"; i=$((i+1)); done
	[ "$n" -lt 40 ] || exit 9
	return 0
}
"""
    r = subprocess.run(['sh', '-c', stubs + body, 'monitor', 'wan', 't830:cid1'],
                       env=dict(os.environ, RESULTS=' '.join(results), SC_HANDOFF_LOST_POLLS=polls),
                       capture_output=True, text=True)
    return r.returncode, r.stdout.splitlines()


class MonitorRedial(unittest.TestCase):
    def test_session_that_stays_lost_asks_netifd_for_a_new_one(self):
        code, out = monitor(['1', '1', '1'])
        self.assertEqual(code, 1)
        self.assertEqual(out[-2:], ['log wan session lost; native netifd retry with a new session',
                                    'setup_failed wan'])
        self.assertEqual(sum(l.startswith('reconcile') for l in out), 3)

    def test_recovered_session_resets_the_count(self):
        code, out = monitor(['1', '1', '0', '1', '1', '1'])
        self.assertEqual(code, 1)
        self.assertEqual(sum(l.startswith('reconcile') for l in out), 6)
        self.assertEqual(out.count('setup_failed wan'), 1)

    def test_superseded_session_exits_quietly(self):
        code, out = monitor(['1', '2'])
        self.assertEqual(code, 0)
        self.assertNotIn('setup_failed wan', out)


class ReconcileResult(unittest.TestCase):
    def test_withdrawn_lease_reports_failure(self):
        # Observed 16 Dec: reconcile returned the withdrawal's own success, so the monitor
        # never counted a lost session.
        r, calls = sh('''
stale
cellular_status() { return 1; }
sc_handoff_withdraw() { printf 'withdraw %s\\n' "$2" >> "$CALLS"; return 0; }
sc_handoff_reconcile wan t830:cid1; echo "result=$?"
''')
        self.assertIn('result=1', r.stdout)
        self.assertIn('withdraw t830:cid1', calls)

    def test_superseded_session_is_not_a_failure(self):
        r, calls = sh('''
stale
cellular_status() { return 1; }
sc_handoff_reconcile wan t830:cid9; echo "result=$?"
''')
        self.assertIn('result=2', r.stdout)


if __name__ == '__main__':
    unittest.main()
