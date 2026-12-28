#!/usr/bin/env python3
"""Execute the shipped RG500L supervisor functions with disposable child processes.

Only the runtime-marker executable is replaced by a local recorder. No vendor
binary, device node, modem operation or root permission is needed. --helper also
allows the same checks against the native APK's extracted payload.
"""
import argparse
import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FEED = ROOT / 'distribution/openwrt/feed/modem-runtime/modem-runtime-rg500l'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--helper', type=Path, default=FEED / 'files/usr/libexec/e5-radio/supervise.sh')
    parser.add_argument('--run', type=Path, help='also execute the actual packaged start function (Linux /proc required)')
    args = parser.parse_args()
    source = args.helper.read_text()
    cases = [
        ('healthy', '''
sleep 30 & children=$!
check_children
: > "$RT/continued"
stop_all
''', 0, False, True, False),
        ('child lost during startup', '''
sleep 30 & children=$!
(exit 0) & dead=$!
wait "$dead"
children="$children $dead"
: > "$RT/ready"
check_children
: > "$RT/continued"
''', 1, False, False, False),
        ('child fault logger fails', '''
state() { reported_fault=1; printf '%s\\n' "$1" >> "$RT/state"; return 1; }
(exit 0) & children=$!
wait "$children"
: > "$RT/ready"
check_children
: > "$RT/continued"
''', 1, False, False, False),
        ('unexpected startup failure', '''
sleep 30 & children=$!
: > "$RT/ready"
exit 17
''', 17, False, False, True),
        ('early preflight failure', '''
unset -f stop_all
: > "$RT/ready"
exit 23
''', 23, False, False, True),
        ('administrative stop', '''
sleep 30 & children=$!
: > "$RT/ready"
state stopping
stop_all
exit 0
''', 0, False, False, False),
    ]
    for name, body, status, ready, continued, fallback in cases:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            owner = root / 'record-owner'
            owner.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$RT/owner-calls"\n')
            owner.chmod(0o700)
            helper = root / 'supervise.sh'
            helper.write_text(source.replace('/usr/sbin/superconsole-radiod', shlex.quote(str(owner))))
            script = '''set -eu
RT=$1; export RT
reported_fault=0
children=
. "$2"
state() {
    printf '%s\\n' "$1" >> "$RT/state"
    case "$1" in "child "*) reported_fault=1 ;; esac
}
stop_all() {
    rm -f "$RT/ready"
    printf 'cleanup\\n' >> "$RT/cleanup"
    for p in $children; do kill "$p" 2>/dev/null || true; done
    for p in $children; do wait "$p" 2>/dev/null || true; done
    children=
}
trap supervisor_exit EXIT
''' + body
            result = subprocess.run(['sh', '-c', script, 'fixture', str(root), str(helper)],
                                    capture_output=True, text=True, timeout=5)
            assert result.returncode == status, (name, result.returncode, result.stderr)
            assert (root / 'ready').exists() == ready, name
            assert (root / 'continued').exists() == continued, name
            calls = (root / 'owner-calls').read_text() if (root / 'owner-calls').exists() else ''
            assert bool(calls) == fallback, (name, calls)
            if fallback:
                assert calls.endswith(' fault supervisor_exit\n'), (name, calls)
            if name.startswith('child'):
                assert 'exited; stopping radio stack' in (root / 'state').read_text(), name
                assert (root / 'cleanup').read_text() == 'cleanup\n', name
            print('PASS', name)
    if args.run is not None:
        assert Path('/proc/self/comm').exists(), 'native start checks require Linux /proc'
        run = args.run.read_text()
        # Execute the shipped function, not a test implementation of its ordering.
        start = 'start() {' + run.split('\nstart() {', 1)[1].split('\n}\n', 1)[0] + '\n}\n'
        for tool, success in [('sleep', True), ('wrapped', False)]:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for name in ['bin', 'log', 'pid']:
                    (root / name).mkdir()
                shutil.copyfile('/bin/sleep', root / 'bin/sleep')
                (root / 'bin/sleep').chmod(0o700)
                (root / 'bin/wrapped').write_text('#!/bin/sh\nexec /bin/sleep 30\n')
                (root / 'bin/wrapped').chmod(0o700)
                owner = root / 'record-owner'
                owner.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$RT/owner-calls"\n')
                owner.chmod(0o700)
                helper = root / 'supervise.sh'
                helper.write_text(source.replace('/usr/sbin/superconsole-radiod', shlex.quote(str(owner))))
                script = '''set -eu
RT=$1; export RT
reported_fault=0; children=
. "$2"
stop_all() {
    for p in $children; do kill "$p" 2>/dev/null || true; done
    for p in $children; do wait "$p" 2>/dev/null || true; done
    children=
}
trap supervisor_exit EXIT
''' + start + '''
if start "$RT" "$3" 30; then
    stop_all
    exit 0
fi
exit 17
'''
                result = subprocess.run(['sh', '-c', script, 'fixture', str(root), str(helper), tool],
                                        capture_output=True, text=True, timeout=5)
                assert result.returncode == (0 if success else 17), (tool, result.stderr)
                pid = int((root / 'pid' / tool).read_text())
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    pass
                else:
                    raise AssertionError(f'{tool}: started child survived supervisor exit')
                print('PASS native start ownership and cleanup', tool)
    print('PASS actual supervisor functions; disposable children and marker dependency only; no hardware')


if __name__ == '__main__':
    main()
