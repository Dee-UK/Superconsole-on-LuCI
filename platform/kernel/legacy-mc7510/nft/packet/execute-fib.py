#!/usr/bin/env python3
"""Check the real prepared FIB flags branch against retained instructions offline."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

BASE = Path(__file__).resolve().parent
PACKET = runpy.run_path(str(BASE/'compile.py'))
FRAMEWORK = Path('/Applications/UTM.app/Contents/Frameworks/qemu-aarch64-softmmu.framework/Versions/A/qemu-aarch64-softmmu')
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def validate_log(log):
    if (log.count('RETAINED_FIB_DEVICE_FLAGS_96_CASES_PASS') != 1 or log.count('FIB_DEVICE_ALL_PASS') != 1
            or any(word in log for word in ['FAIL', 'EXCEPTION', 'UNEXPECTED'])):
        raise ValueError('actual FIB device flags witness failed')


def execute(a):
    out = a.out.resolve(); out.mkdir(parents=True, exist_ok=False)
    report_path = a.artifacts/'legacy-fib-device-compiler.json'
    report = json.loads(report_path.read_text())
    elf = (a.artifacts/'fib-fixture.elf').read_bytes(); image = a.image.read_bytes()
    PACKET['SYMBOLS']['inspect'](image)
    if (report['reference-id'] != 'mc7510-stock54-nft-fib-device-source.1' or report['fixture-executed'] is not False
            or report['fixture-elf-sha256'] != sha(elf) or report['kernel-image-sha256'] != sha(image)
            or report['source-sha256'] != {n: sha((BASE/n).read_bytes()) for n in report['source-sha256']}):
        raise ValueError('matching compiled FIB fixture/source identities required')
    PACKET['verify_payloads'](elf, image, {})
    command = [str(a.launcher.resolve()), '-machine', 'virt', '-accel', 'tcg', '-cpu', 'max',
               '-m', '128', '-smp', '1', '-nic', 'none', '-nographic', '-monitor', 'none',
               '-serial', 'stdio', '-kernel', str((a.artifacts/'fib-fixture.elf').resolve())]
    with (out/'guest.log').open('wb') as log:
        process = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=25)
    if process.returncode: raise ValueError('emulator failed; retain guest.log')
    validate_log((out/'guest.log').read_text())
    result = {'version': 1, 'reference-id': 'mc7510-stock54-nft-fib-device-witness.1',
              'scope': 'Actual prepared inline FIB consumer, host-type zeroed skb and retained dev_get_flags',
              'compiler-reference-sha256': sha(report_path.read_bytes()),
              'kernel-image-sha256': sha(image), 'fixture-elf-sha256': sha(elf),
              'actual-consumer-cases': 96, 'conflicting-native-offset-control-required-every-case': True,
              'retained-loopback-flags-offset': 536,
              'current-header-flags-offset': report['probe-profiles']['native']['native-header-flags-offset'],
              'actual-prepared-inline-body-used': True, 'retained-instructions-byte-identical': True,
              'existing-QEMU-framework-sha256': sha(FRAMEWORK.read_bytes()),
              'launcher-sha256': sha(a.launcher.read_bytes()), 'guest-log-sha256': sha((out/'guest.log').read_bytes()),
              'Linux-booted': False, 'module-entry-called': False, 'hardware-accessed': False,
              'individual-packet-type-bits-qualified': False, 'whole-shared-structures-qualified': False,
              'new-module-admission': False, 'full-fw4-qualified': False, 'deployment-authorised': False}
    (out/'legacy-fib-device-witness.json').write_text(json.dumps(result, indent=2)+'\n')
    print('PASS 96 actual FIB device-flag cases; conflicting native offsets rejected')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['artifacts', 'image', 'launcher', 'out']: parser.add_argument('--'+name, type=Path, required=True)
    execute(parser.parse_args())
