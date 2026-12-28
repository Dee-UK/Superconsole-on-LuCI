#!/usr/bin/env python3
"""Execute only the compiled bare-metal witness with existing installed QEMU."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

BASE = Path(__file__).resolve().parent
COMPILE = runpy.run_path(str(BASE/'compile.py'))
FRAMEWORK = Path('/Applications/UTM.app/Contents/Frameworks/qemu-aarch64-softmmu.framework/Versions/A/qemu-aarch64-softmmu')
MARKERS = ['ACTUAL_UKL_DEVICE_TYPE_MAC_AND_MODEM_MTU_PASS',
           'ACTUAL_UKL_PACKET_MARK_PRIORITY_MATCH_WRITE_PASS',
           'ACTUAL_UKL_PACKET_HEADER_COPY_AND_SCRUB_PASS', 'SHARED_FIELDS_ALL_PASS']
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def validate_log(log):
    if any(log.count(marker) != 1 for marker in MARKERS) or any(word in log for word in ['FAIL', 'EXCEPTION', 'UNEXPECTED']):
        raise ValueError('bounded retained-instruction fixture failed')


def execute(a):
    out = a.out.resolve(); out.mkdir(parents=True, exist_ok=False)
    report = json.loads((a.artifacts/'legacy-shared-fields-compiler.json').read_text())
    elf = (a.artifacts/'fixture.elf').read_bytes(); image = a.image.read_bytes()
    COMPILE['SYMBOLS']['inspect'](image)
    lock = json.loads((BASE/'stock-witnesses.lock.json').read_text())
    modules = {n: (a.stock/n).read_bytes() for n in lock['stock-binaries']}
    if (report['reference-id'] != 'mc7510-stock54-shared-fields-compiler.1' or report['fixture-executed'] is not False
            or sha(elf) != report['fixture-elf-sha256'] or sha(image) != report['kernel-image-sha256']
            or {n: sha(raw) for n, raw in modules.items()} != lock['stock-binaries']
            or report['source-sha256'] != {n: sha((BASE/n).read_bytes()) for n in report['source-sha256']}):
        raise ValueError('exact native compiler/source identities required')
    COMPILE['verify_payloads'](elf, image, modules)
    command = [str(a.launcher.resolve()), '-machine', 'virt', '-accel', 'tcg', '-cpu', 'max',
               '-m', '128', '-smp', '1', '-nic', 'none', '-nographic', '-monitor', 'none',
               '-serial', 'stdio', '-kernel', str((a.artifacts/'fixture.elf').resolve())]
    with (out/'guest.log').open('wb') as log:
        process = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=25)
    if process.returncode: raise ValueError('emulator failed; retain guest.log')
    validate_log((out/'guest.log').read_text())
    bits = report['current-header-bit-encodings']
    expected = {'packet_flags': {'128': 15}, 'forwarding_marks': {'131': 6}}
    result = {'version': 1, 'reference-id': 'mc7510-stock54-shared-fields-witness.1',
              'scope': 'Bounded execution of exact retained helpers and stock xtables text on synthetic objects',
              'compiler-reference-sha256': sha((a.artifacts/'legacy-shared-fields-compiler.json').read_bytes()),
              'kernel-image-sha256': sha(image), 'fixture-elf-sha256': sha(elf),
              'stock-binaries': lock['stock-binaries'], 'markers': MARKERS,
              'kernel-image-and-stock-text-byte-identical': True,
              'observed-fields': report['historical-retained-fields'],
              'current-header-fields': report['current-header-fields'],
              'field-differences': report['field-differences'],
              'observed-combined-clear-masks': expected,
              'combined-mask-differences': {n: {'observed': value, 'current-header': bits[n]}
                                            for n, value in expected.items() if bits[n] != value},
              'individual-trace-type-DF-bit-positions-qualified': False,
              'existing-QEMU-framework-sha256': sha(FRAMEWORK.read_bytes()),
              'launcher-sha256': sha(a.launcher.read_bytes()),
              'launcher-source-sha256': sha((BASE/'qemu-launch.c').read_bytes()),
              'guest-log-sha256': sha((out/'guest.log').read_bytes()),
              'limits': ['Single CPU and synthetic linear/unshared skbs; no Linux scheduling or RCU',
                         'Copy/scrub uses no live dst/conntrack/extension references',
                         'Device list/MAC and raw MTU callback only; no CCCI/DPMAIF initialization',
                         'Some helpers are unexported execution witnesses, never proposed module imports',
                         'No whole device/skb layout, independent trace/type/DF bits or callback lifetime qualification'],
              'Linux-booted': False, 'module-entry-called': False, 'new-module-admission': False,
              'whole-shared-structures-qualified': False, 'full-fw4-qualified': False,
              'hardware-accessed': False, 'deployment-authorised': False}
    (out/'legacy-shared-fields-witness.json').write_text(json.dumps(result, indent=2)+'\n')
    print('PASS bounded retained packet/device instructions; full fw4 admission remains closed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['artifacts', 'image', 'stock', 'launcher', 'out']: parser.add_argument('--'+name, type=Path, required=True)
    execute(parser.parse_args())
