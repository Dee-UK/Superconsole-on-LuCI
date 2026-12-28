#!/usr/bin/env python3
"""Run the actual readiness shell with local paths and fake ubus/radio/time.

No modem executables run. Character devices use /dev/null symlinks; the ATCI
socket is real. JSON replies are parsed by the fixture, not target jsonfilter.
This is a host lifecycle regression, not native procd or hardware acceptance.
"""
import hashlib
import json
import os
from pathlib import Path
import select
import socket
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT.parents[1] / 'distribution/openwrt/feed/modem-runtime/modem-runtime-rg600l/files/y5-modem-ready'

MOCK = r'''#!/usr/bin/env python3
import json, os, pathlib, re, sys
root = pathlib.Path(os.environ['Y5_FIXTURE'])
if pathlib.Path(sys.argv[0]).name == 'ubus':
    assert sys.argv[1:6] == ['-t', '1', 'call', 'service', 'list']
    name = json.loads(sys.argv[6])['name']
    if (root / 'ubus-fail').exists(): sys.exit(1)
    print((root / (name + '.json')).read_text())
else:
    assert sys.argv[1] == '-s' and sys.argv[3] == '-e'
    match = re.fullmatch(r"@\['([^']+)'\]\.instances\.([a-z_]+)\.running", sys.argv[4])
    assert match
    try:
        value = json.loads(sys.argv[2])[match[1]]['instances'][match[2]]['running']
    except (ValueError, KeyError, TypeError): sys.exit(1)
    print(json.dumps(value))
'''


class Readiness(unittest.TestCase):
    def test_transport_lifecycle(self):
        with tempfile.TemporaryDirectory(prefix='y5-ready-', dir='/tmp') as tmp:
            root = Path(tmp)
            state = root / 'state'
            state.mkdir()
            (state / 'ready').touch()  # inherited stale marker must be removed
            for name in ('ubus', 'jsonfilter'):
                path = root / name
                path.write_text(MOCK)
                path.chmod(0o755)
            radio = root / 'radio'
            radio.write_text('#!/bin/sh\n'
                             'echo "$1" >> "$Y5_FIXTURE/radio-calls"\n'
                             'if [ "$1" = start ] && [ -f "$Y5_FIXTURE/start-fail" ]; then\n'
                             '  rm "$Y5_FIXTURE/start-fail"; exit 1\nfi\n')
            radio.chmod(0o755)
            nodes = [root / f'node{n}' for n in (2, 3, 10, 11)]
            for node in nodes:
                node.symlink_to('/dev/null')
            sock = socket.socket(socket.AF_UNIX)
            self.addCleanup(sock.close)
            sock.bind(str(root / 'atci'))
            services = {'y5-modem': ['ccci_fsd'], 'y5-modem-radio': [
                'eif_confirm', 'ql_netd', 'ql_ril_service', 'atci_service', 'atcid']}

            def setup(ccci='md1:4', missing=None, ubus_fail=False, malformed=False):
                (root / 'boot').write_text(ccci + '\n')
                fail = root / 'ubus-fail'
                if ubus_fail:
                    fail.touch()
                else:
                    fail.unlink(missing_ok=True)
                for service, names in services.items():
                    data = {service: {'instances': {name: {'running': name != missing}
                                                   for name in names}}}
                    (root / (service + '.json')).write_text(
                        '{' if malformed else json.dumps(data))

            source = WORKER.read_text()
            replacements = {'/var/run/y5-modem': str(state),
                            '/etc/init.d/y5-modem-radio': str(radio),
                            '/sys/kernel/ccci/boot': str(root / 'boot'),
                            '/dev/atci-service': str(root / 'atci')}
            replacements.update({f'/dev/ttyCMIPC{n}': str(node)
                                 for n, node in zip((2, 3, 10, 11), nodes)})
            for old, new in replacements.items():
                source = source.replace(old, new)
            ticks_r, ticks_w = os.pipe()
            acks_r, acks_w = os.pipe()
            harness = (f'sleep() {{ printf "tick\\n" >&{ticks_w}; '
                       f'IFS= read -r reply <&{acks_r}; '
                       '[ "$reply" != stop ] || kill -TERM $$; }\n'
                       'logger() { printf "%s\\n" "$*" >> "$Y5_FIXTURE/diagnostics"; }\n')
            script = root / 'worker.sh'
            script.write_text(harness + source)
            env = dict(os.environ, Y5_FIXTURE=tmp,
                       PATH=tmp + os.pathsep + os.environ['PATH'])
            setup(ccci='md1:40')
            process = subprocess.Popen(['/bin/sh', str(script)], env=env,
                                       pass_fds=(ticks_w, acks_r),
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            os.close(ticks_w)
            os.close(acks_r)
            cycles = 0
            try:
                def observe(ready):
                    nonlocal cycles
                    self.assertTrue(select.select([ticks_r], [], [], 10)[0],
                                    'worker failed to reach observation point')
                    self.assertEqual(os.read(ticks_r, 5), b'tick\n')
                    self.assertEqual((state / 'ready').exists(), ready,
                                     f'readiness at cycle {cycles}')
                    cycles += 1

                def advance():
                    os.write(acks_w, b'next\n')

                observe(False)  # exact CCCI decoding, stale ready withdrawn
                (root / 'start-fail').touch()
                setup()
                advance()
                observe(False)  # service start failure is retried
                advance()
                observe(True)   # no SIM response or registration is needed
                for name in sum(services.values(), []):
                    setup(missing=name)
                    advance()
                    observe(False)
                    setup()
                    advance()
                    observe(True)  # existing procd owner restored the service
                for mode in ('ubus', 'json'):
                    setup(ubus_fail=mode == 'ubus', malformed=mode == 'json')
                    advance()
                    observe(False)
                    setup()
                    advance()
                    observe(True)
                nodes[0].unlink()
                advance()
                observe(False)
                nodes[0].symlink_to('/dev/null')
                advance()
                observe(True)
                (root / 'atci').unlink()
                advance()
                observe(False)
                sock.close()
                sock = socket.socket(socket.AF_UNIX)
                self.addCleanup(sock.close)
                sock.bind(str(root / 'atci'))
                advance()
                observe(True)
                setup(ccci='md1:0')
                advance()
                observe(False)  # stop once when CCCI leaves READY
                for _ in range(94):
                    advance()
                    observe(False)
                self.assertEqual(len((root / 'diagnostics').read_text().splitlines()), 1)
                setup()
                advance()
                observe(True)   # observation survives initial 180-second window
                os.write(acks_w, b'stop\n')
                out, err = process.communicate(timeout=10)
                self.assertEqual(process.returncode, 0, (out, err))
                self.assertFalse((state / 'ready').exists())
                self.assertEqual((root / 'radio-calls').read_text().splitlines(),
                                 ['start', 'start', 'stop', 'start', 'stop'])
                print(json.dumps({'schema': 1, 'kind': 'host-shell-lifecycle',
                                  'worker_sha256': hashlib.sha256(WORKER.read_bytes()).hexdigest(),
                                  'observed_cycles': cycles,
                                  'hardware_qualified': False}, sort_keys=True))
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()
                os.close(ticks_r)
                os.close(acks_w)


if __name__ == '__main__':
    unittest.main()
