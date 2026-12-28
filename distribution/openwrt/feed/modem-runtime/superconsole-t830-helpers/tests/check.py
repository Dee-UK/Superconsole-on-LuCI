#!/usr/bin/env python3
"""Owned workers against synthetic MIPC libraries; no vendor executable or hardware.

Run in the existing SDK job's host environment. Private headers are compile-only;
all transport activity is implemented by the source-controlled fake libraries.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--headers', type=Path, required=True)
p.add_argument('--work', type=Path, required=True)
p.add_argument('--artifacts', type=Path, required=True)
a = p.parse_args()
src = Path(__file__).resolve().parents[1] / 'src'
a.work.mkdir(parents=True, exist_ok=True)
a.artifacts.mkdir(parents=True, exist_ok=True)
reference = json.loads((src.parent / 'ABI.json').read_text())['api_reference']
flags = [os.environ.get('HOSTCC', 'cc'), '-D_LINUX', '-DSC_API_REFERENCE="' + reference + '"', '-g', '-O1', '-fno-omit-frame-pointer',
         '-fsanitize=address,undefined', '-I' + str(a.headers / 'msg'),
         '-I' + str(a.headers / 'common'), '-I' + str(src / 'observer'), '-I' + str(src / 'session')]
shared = ['-shared', '-fPIC']
commands = [
    flags + [str(src / 'observer/main.c'), str(src / 'observer/observer.c'), '-ldl', '-o', str(a.work / 'observer')],
    flags + shared + [str(src / 'observer/tests/fake_mipc.c'), '-o', str(a.work / 'observer-fake.so')],
    flags + shared + ['-DSC_FAKE_MISSING_API', str(src / 'observer/tests/fake_mipc.c'), '-o', str(a.work / 'observer-missing.so')],
    flags + [str(src / 'session/main.c'), str(src / 'session/session.c'), str(src / 'observer/observer.c'), '-ldl', '-o', str(a.work / 'session')],
    flags + shared + [str(src / 'session/tests/fake_mipc.c'), '-o', str(a.work / 'session-fake.so')],
    flags + shared + [str(src / 'radio/tests/fake-mipc.c'), '-o', str(a.work / 'radio-fake.so')],
]
# Test-only library selection is a compile-time argument, never a product fallback.
for name, source in [('radio', 'at-worker.c'), ('measurements', 'measurements.c')]:
    commands.append(flags + ['-DER701_RADIO_LIBRARY="' + str(a.work / 'radio-fake.so') + '"',
                             str(src / 'radio' / source), '-ldl', '-o', str(a.work / name)])
with (a.artifacts / 'compile.log').open('w') as log:
    for command in commands:
        subprocess.run(command, check=True, stdout=log, stderr=log)
for name, arguments in [
    ('observer', ['--missing-library', str(a.work / 'observer-missing.so')]),
    ('session', []),
]:
    with (a.artifacts / (name + '.log')).open('w') as log:
        subprocess.run(['python3', str(src / name / 'tests' / ('test_' + name + '.py')),
                        '--binary', str(a.work / name), '--library', str(a.work / (name + '-fake.so')),
                        '--report', str(a.artifacts / (name + '.json'))] + arguments,
                       check=True, stdout=log, stderr=subprocess.STDOUT,
                       env=dict(os.environ, ASAN_OPTIONS='detect_leaks=0:abort_on_error=1', UBSAN_OPTIONS='halt_on_error=1'))

cases = []
def run(name, args=(), extra=None, valid=True):
    env = dict(os.environ, ASAN_OPTIONS='detect_leaks=0:abort_on_error=1', UBSAN_OPTIONS='halt_on_error=1')
    env.update(extra or {})
    r = subprocess.run([str(a.work / name)] + list(args), env=env, text=True,
                       capture_output=True, timeout=8)
    assert 'Sanitizer' not in r.stderr and 'runtime error:' not in r.stderr, r.stderr
    assert (r.returncode == 0) == valid, (name, args, extra, r.returncode, r.stderr)
    if not valid:
        assert not r.stdout, 'failed query must not return partial telemetry'
    return r.stdout

for query in ['serving', 'channels', 'carriers', 'paths', 'operator']:
    out = run('radio', [query])
    assert out.strip()
    if query == 'serving':
        assert json.loads(out)['registration'] == 1
    elif query == 'channels':
        assert out.endswith('DONE\t1\n')
    cases.append(query)
for name, args in [('radio', ['carriers']), ('measurements', [])]:
    for error in ['SC_NULL_REPLY', 'SC_BAD_RESULT_WIDTH', 'SC_MODEM_ERROR']:
        run(name, args, {error: '1'}, valid=False)
        cases.append(name + ':' + error)
run('radio', ['not-a-query'], valid=False)
for error in ['SC_BAD_CHANNEL_COUNT', 'SC_SHORT_RECORD']:
    run('radio', ['channels'], {error: '1'}, valid=False)
    cases.append('channels:' + error)
run('radio', ['carriers'], {'SC_OVERSIZE': '1'}, valid=False)
assert 'DONE' in run('measurements')
cases += ['unknown query refused', 'oversized response refused', 'measurements']
(a.artifacts / 'radio.json').write_text(json.dumps({'passed': True, 'cases': cases,
    'device_access': False, 'vendor_library_executed': False}, indent=2) + '\n')
print('PASS owned T830 worker boundary tests; hardware and firmware ABI qualification remain separate')
