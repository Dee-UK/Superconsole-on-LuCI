"""Compile just the two verified relocation recipes for the E5 ARM64 target."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

def build(base,out,full):
    d=out/'internal/e5local'
    d.mkdir(exist_ok=True,parents=True)
    src=(base/'owner.go').read_text()
    # Use exactly the desktop assembler's range checking and transformations.
    structs=src[src.index('type input struct'):src.index('type plan struct')]
    code=src[src.index('func materialize('):src.index('func fill(')]
    (d/'recipe.go').write_text('package main\nimport "errors"\n'+structs+code)
    (d/'main.go').write_bytes((base/'e5local/main.go').read_bytes())
    (d/'main_test.go').write_bytes((base/'e5local/main_test.go').read_bytes())
    pair=[]
    for name in ('atcid','ql_ril_service'):
        output,=[v for v in full['inputs'] if v['paths'][0]=='usr/bin/'+name]
        factory=full['sources'][output['source']]
        assert factory['paths']==['usr/bin/'+name] and 'data' not in output and 'data' not in factory
        pair.append(dict(Name=name,Factory=factory,Output=output))
    (d/'pair.json').write_text(json.dumps(pair,sort_keys=True,separators=(',',':')))
    subprocess.run(['go','build','-trimpath','-buildvcs=false','-ldflags=-s -w -buildid=','-o','radio-helper.bin','./internal/e5local'],cwd=out,check=True,env=dict(os.environ,GOOS='linux',GOARCH='arm64',CGO_ENABLED='0',GOPROXY='off'))
    h=hashlib.sha256((out/'radio-helper.bin').read_bytes()).hexdigest()
    (out/'radio_pins.go').write_text('package main\nconst helperDigest = "'+h+'"\nconst atcidDigest="'+pair[0]['Output']['sha']+'"\nconst rilDigest="'+pair[1]['Output']['sha']+'"\n')
