#!/usr/bin/env python3
"""Exercise actual provider stop/callback/release bodies with retained consumers."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

BASE=Path(__file__).resolve().parent
FUNCTION=runpy.run_path(str(BASE.parent/'power/consumer/prepare.py'))['function']


def check(sanitize=True):
    source=(BASE/'native-nvmem.c').read_text();start=source.index('struct sc_ab0_nvmem {');end=source.index('\n};',start)+3
    state=source[start:end]
    helpers='\n'.join(FUNCTION(source,n) for n in ['sc_ab0_errno','sc_ab0_read','sc_ab0_write','sc_ab0_release','sc_ab0_stop'])
    variants=[('actual',helpers),('unsafe-late-IO',helpers.replace('if (state->stopped) {','if (0 && state->stopped) {',2)),
              ('unsafe-premature-free',helpers.replace('device_unregister(&state->provider);','device_unregister(&state->provider);\n\tsc_ab0_release(&state->provider);'))]
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory)
        for name,body in variants:
            text=(BASE/'lifetime-model.c').read_text().replace('/* STATE */',state).replace('/* HELPERS */',body)
            c=root/(name+'.c');exe=root/name;c.write_text(text)
            built=subprocess.run(['cc','-std=c11','-O1','-Wall','-Wextra','-Werror','-pthread','-I',str(BASE),
                                  *(['-fsanitize=address,undefined'] if sanitize else []),str(c),'-o',str(exe)],capture_output=True,text=True,timeout=30)
            if built.returncode:raise ValueError('lifetime fixture compilation: '+built.stderr)
            ran=subprocess.run([str(exe)],capture_output=True,text=True,timeout=30)
            if name=='actual':
                match=re.search(r'^PASS NVMEM_LIFETIME (\d+) cases;',ran.stdout,re.M)
                if ran.returncode or not match:raise ValueError('lifetime fixture failed: '+ran.stderr)
                cases=int(match[1])
            elif not ran.returncode:raise ValueError('unsafe provider lifetime admitted: '+name)
    return {'version':1,'actual-frontend-lifetime-cases':cases,'unsafe-controls-rejected':len(variants)-1,'sanitizers':sanitize,
            'source-sha256':{n:hashlib.sha256((BASE/n).read_bytes()).hexdigest() for n in ['native-nvmem.c','native-nvmem.h','lifetime-model.c']},
            'concurrent-host-request-stop-exercised':True,'retained-consumers-tested':list(range(9)),
            'native-device-NVMEM-references-and-backing-IO':'modeled; not whole Linux runtime qualification','hardware-accessed':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--no-sanitize',action='store_true');p.add_argument('--out',type=Path);a=p.parse_args();r=check(not a.no_sanitize)
    if a.out:
        if a.out.exists():raise ValueError('preserve lifetime evidence')
        a.out.write_text(json.dumps(r,indent=2)+'\n')
    print(f"PASS {r['actual-frontend-lifetime-cases']} actual provider lifetime cases and {r['unsafe-controls-rejected']} controls")
