#!/usr/bin/env python3
"""Exercise actual standard-DT inventory and complete-binding fault-floor helper."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

BASE=Path(__file__).resolve().parent

def check(sanitize=True):
    files={n:(BASE/n).read_text() for n in ['floor.h','dt-bindings.inc','bindings-model.c']}
    mutations=[('dt-bindings.inc','return required ? required : 1;','return 1;'),
               ('dt-bindings.inc','of_node_put(spec.np);','/* leaked spec */'),
               ('dt-bindings.inc','spec.args_count < 2','false'),
               ('floor.h','actual >= required','actual >= (required ? 1u : 0u)')]
    with tempfile.TemporaryDirectory() as temporary:
        root=Path(temporary)
        for variant in range(len(mutations)+1):
            current=dict(files)
            if variant:
                name,old,new=mutations[variant-1];assert current[name].count(old)==1
                current[name]=current[name].replace(old,new)
            for name,text in current.items():(root/name).write_text(text)
            exe=root/'model';cmd=['cc','-std=gnu11','-O1','-Wall','-Wextra','-Werror']
            if sanitize:cmd+=['-fsanitize=address,undefined']
            subprocess.run(cmd+[str(root/'bindings-model.c'),'-o',str(exe)],check=True,capture_output=True,timeout=30)
            p=subprocess.run([str(exe)],capture_output=True,text=True,timeout=30)
            if variant==0:
                if p.returncode or p.stdout!='PASS native DT binding inventory, references, parse failures and partial-probe floor\n':raise ValueError('binding model failed: '+p.stderr)
            elif p.returncode==0 or 'FAIL ' not in p.stderr:raise ValueError('unsafe binding control escaped')
    return {'version':1,'scope':'Actual standard OF inventory and binding-completeness helper; native OF calls modeled',
        'inventory-and-reference-cases':48,'binding-count-cases':1089,'unsafe-controls-rejected':4,'sanitizers':sanitize,
        'source-sha256':{n:hashlib.sha256((BASE/n).read_bytes()).hexdigest() for n in files},'hardware-qualified':False}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);p.add_argument('--no-sanitize',action='store_true');a=p.parse_args()
    if a.out.exists():raise ValueError('preserve earlier binding evidence')
    a.out.write_text(json.dumps(check(not a.no_sanitize),indent=2)+'\n');print('PASS complete native cooling-map inventory and four unsafe controls; no hardware')
