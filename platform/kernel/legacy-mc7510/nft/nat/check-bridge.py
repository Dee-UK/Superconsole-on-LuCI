#!/usr/bin/env python3
"""Exercise the recovered bridge core, never a live NAT registry."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent
MARKERS = ['NAT_BRIDGE_ORDER_SNAPSHOT_LIFETIME_PASS', 'NAT_BRIDGE_EXPLICIT_KEY_PASS',
           'NAT_BRIDGE_FAILURE_UNWIND_PASS', 'NAT_BRIDGE_NAMESPACE_SHUTDOWN_PASS',
           'NAT_BRIDGE_CAPACITY_PASS', 'NAT_BRIDGE_ADMISSION_PASS', 'NAT_BRIDGE_ALL_PASS']
sha = lambda b: hashlib.sha256(b).hexdigest()


def check(sanitize=True):
    code = (BASE/'nat_bridge.c').read_text()
    changes = [('d->priority=s->priority;', 'd->priority=0;'),
               ('clone(&slot->v6,&snapshot,10);', 'clone(&slot->v6,&snapshot,2);'),
               ('b->backend.synchronize(b->backend.opaque);', '/* omitted retirement grace */'),
               ('if(r){retire(b,slot,0,1);goto out;}', 'if(r){retire(b,slot,0,0);goto out;}'),
               ('if(s->dev||s->type>1)', 'if(s->type>1)'),
               ('if(b->dying){r=-108;goto out;}', 'if(0){r=-108;goto out;}')]
    variants = [('actual', code)]
    for i, (old, new) in enumerate(changes):
        if code.count(old) != 1: raise ValueError('NAT bridge mutation anchor differs')
        variants.append(('unsafe-'+str(i), code.replace(old, new)))
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root/'nat_bridge.h').write_bytes((BASE/'nat_bridge.h').read_bytes())
        (root/'nat_fixture.c').write_bytes((BASE/'nat_fixture.c').read_bytes())
        for name, text in variants:
            source = root/(name+'.c'); source.write_text(text); exe = root/name
            command = ['cc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror', '-fno-omit-frame-pointer']
            if sanitize: command += ['-fsanitize=address,undefined']
            built = subprocess.run(command+[str(source), str(root/'nat_fixture.c'), '-o', str(exe)],
                                   text=True, capture_output=True, timeout=30)
            if built.returncode: raise ValueError('NAT fixture compiler failure: '+built.stderr)
            ran = subprocess.run([str(exe)], text=True, capture_output=True, timeout=30)
            if name == 'actual':
                if ran.returncode or ran.stdout.splitlines() != MARKERS:
                    raise ValueError('NAT ownership fixture failed: '+ran.stdout+ran.stderr)
            elif ran.returncode == 0 or 'assert' not in ran.stderr.lower():
                raise ValueError('unsafe NAT variant escaped or failed for an unrelated reason: '+name)
    return {'version': 1, 'source-sha256': {n: sha((BASE/n).read_bytes()) for n in ['nat_bridge.c', 'nat_bridge.h', 'nat_fixture.c']},
            'markers': MARKERS, 'unsafe-mutations-rejected': 6, 'sanitizers': sanitize,
            'scope': 'Actual bridge core with synthetic serialization/family-registration/retirement boundaries',
            'real-Linux-NAT-registry-qualified': False, 'stock-kernel-hook-layout-qualified': False,
            'new-module-admission': False, 'full-fw4-qualified': False, 'hardware-accessed': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True); p.add_argument('--no-sanitize', action='store_true')
    a = p.parse_args()
    if a.out.exists(): raise ValueError('preserve existing NAT fixture receipt')
    a.out.write_text(json.dumps(check(not a.no_sanitize), indent=2)+'\n')
    print('PASS NAT source ownership fixture and six unsafe controls; synthetic boundaries only')
