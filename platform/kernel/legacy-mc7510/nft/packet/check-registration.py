#!/usr/bin/env python3
"""Exercise retained registration helpers using the existing offline unit runner."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

BASE = Path(__file__).resolve().parent
RUNNER = runpy.run_path(str(BASE/'check-index-hooks.py'))
RELEASE = runpy.run_path(str(BASE.parent/'link-reference-modules.py'))
DWARF = runpy.run_path(str(BASE.parents[1]/'tools/inspect-header-dwarf.py'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()
MARKERS = ['RETAINED_PERNET_INIT_12_PASS', 'RETAINED_PERNET_EXIT_5_PASS',
           'RETAINED_MUTEX_INIT_PASS', 'RETAINED_NET_REFERENCE_8_PASS', 'REGISTRATION_ALL_PASS']


def check(a):
    a.out.mkdir(parents=True, exist_ok=False)
    manifest = json.loads((a.release/'manifest.json').read_text())
    module = RELEASE['release_artifact'](a.release, manifest, a.module+'.ko')
    RELEASE['CORE']['ELF']['unversioned_module'](module.read_bytes())
    dump = subprocess.check_output([str(a.readelf), '--debug-dump=info', '--wide', str(module)], text=True, timeout=30)
    types = DWARF['parse'](dump, ['pernet_operations', 'mutex', 'net'])
    definitions = []
    for prefix, name, members in [('PER', 'pernet_operations', {'INIT': 'init', 'EXIT': 'exit', 'BATCH': 'exit_batch', 'ID': 'id', 'SIZE': 'size'}),
                                   ('MUTEX', 'mutex', {'OWNER': 'owner', 'WAIT_LOCK': 'wait_lock', 'OSQ': 'osq', 'WAIT_LIST': 'wait_list'})]:
        t = types[name]
        if not 0 < t.get('byte-size', 0) <= 96 or t['unresolved-or-bit-members']:
            raise ValueError('bounded direct compiler layout required: '+name)
        definitions.append('#define '+prefix+'_BYTES '+str(t['byte-size']))
        for label, field in members.items():
            value = t['direct-members'][field]
            if not 0 <= value <= t['byte-size']-8: raise ValueError('compiler field outside unit object')
            definitions.append('#define '+prefix+'_'+label+' '+str(value))
    count = types['net']['direct-members']['count']
    if not 0 <= count <= 124: raise ValueError('compiler namespace count outside synthetic object')
    definitions.append('#define NET_COUNT '+str(count))
    (a.out/'registration-layout.h').write_text('\n'.join(definitions)+'\n')
    (a.out/'registration-fixture.c').write_bytes((BASE/'registration-fixture.c').read_bytes())
    raw = a.image.read_bytes(); _, symbols, _ = RUNNER['PACKET']['SYMBOLS']['inspect'](raw)
    helpers = {n: symbols[n] for n in ['__mutex_init', 'memset', 'memcpy', 'memcmp', 'copy_net_ns']}
    helpers.update(retained_ops_init=symbols['ops_init'], retained_ops_exit_list=symbols['ops_exit_list'])
    helpers['retained_put_net'] = symbols['put_net']
    elf, log = RUNNER['run_fixture'](a, raw, helpers, str((a.out/'registration-fixture.c').resolve()))
    if any(log.splitlines().count(n) != 1 for n in MARKERS) or any(n in log for n in ['FAIL', 'EXCEPTION', 'UNEXPECTED']):
        raise ValueError('retained registration helper fixture failed')
    result = {'version': 1, 'scope': 'Actual unchanged retained helpers with synthetic descriptors only',
              'image-sha256': sha(raw), 'fixture-elf-sha256': sha(elf),
              'source-sha256': {n: sha((BASE/n).read_bytes()) for n in
                                ['registration-fixture.c', 'check-registration.py', 'fixture-start.S', 'check-index-hooks.py']},
              'helper-offsets': helpers, 'init-cases': 12, 'exit-cases': 5, 'mutex-init-cases': 1,
              'namespace-reference-cases': 8, 'namespace-reference-scope': 'Existing namespace only; non-final counts2..9, no namespace creation or final release',
              'unexported-helpers-are-execution-witnesses-not-proposed-module-imports': True,
              'compiler-types': types, 'module-artifact': a.module+'.ko',
              'module-sha256': sha(module.read_bytes()), 'source-build-id': manifest['build_id'],
              'source-manifest-sha256': sha((a.release/'manifest.json').read_bytes()),
              'initialization-scope': 'No allocation; native init callback receives the exact net pointer and preserves error returns',
              'teardown-scope': 'Empty direct-exit lists and opaque batch-only lists; no scheduler call',
              'mutex-scope': 'Native 32-byte initialization only, not lock contention',
              'kernel-instructions-unchanged': True, 'compiler-sha256': sha(a.compiler.read_bytes()),
              'launcher-sha256': sha(a.launcher.read_bytes()), 'guest-log-sha256': sha(log.encode()),
              'markers': MARKERS, 'native-allocator-or-scheduler-executed': False,
              'concurrent-RCU-qualified': False, 'module-entry-called': False,
              'Linux-booted': False, 'new-module-admission': False, 'hardware-accessed': False}
    (a.out/'registration-result.json').write_text(json.dumps(result, indent=2)+'\n')
    print('PASS retained registration init12/exit5/mutex1/netref8; synthetic objects, no target operation')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['image', 'release', 'readelf', 'compiler', 'launcher', 'out']: p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--module', required=True)
    check(p.parse_args())
