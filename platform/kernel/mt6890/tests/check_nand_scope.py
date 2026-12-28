#!/usr/bin/env python3
"""Exercise actual preserved NANDX write/erase guards over all physical offsets in a model."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from source_tools import function
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tree',type=Path,required=True);a=p.parse_args()
raw=(a.tree/'drivers/mtd/nandx/core/core_io.c').read_bytes()
entries='\n'.join(function(raw.decode(),n) for n in ('nandx_write','nandx_erase','nandx_write_raw_pages'))
prefix=(HERE/'nand-prefix.c.in').read_text().replace('0x229c0000U','0x13600000U')
boundary=(HERE/'nand-boundary.c.in').read_text().replace('static void fresh(void){','static int e5_ubi_a_armed=1;\n#define atomic_read(p) (*(p))\nstatic void fresh(void){')
main=(HERE/'nand-main.c.in').read_text().replace('0x229c0000ULL,end=0x22a00000ULL','0x13600000ULL,end=0x17600000ULL')
main=main.replace('if(off==first)','if(off>=first&&off<end)').replace('allowed_write==1&&allowed_erase==1','allowed_write==256&&allowed_erase==256')
main=main.replace('first,262145)==-EROFS','end-262144,262145)==-EROFS')
main=main.replace('nandx_erase(first+4096,4096)==-EROFS','nandx_erase(first+4096,4096)==-EINVAL').replace('nandx_erase(first,4096)==-EROFS','nandx_erase(first,4096)==-EINVAL')
main=main.replace(r'\"allowed_blocks\":1',r'\"allowed_blocks\":256')
anchor=' for(u64 off=0;off<state.info.total_size;off+=262144){'
assert main.count(anchor)==1
main=main.replace(anchor,''' e5_ubi_a_armed=0;
 for(u64 off=0;off<state.info.total_size;off+=262144){
  fresh();CHECK(nandx_write(data[0],NULL,off,4096)==(off>=first&&off<end?-EPERM:-EROFS)&&backend==0);
  fresh();CHECK(nandx_erase(off,262144)==(off>=first&&off<end?-EPERM:-EROFS)&&backend==0);
 }
 e5_ubi_a_armed=1;
'''+anchor)
with tempfile.TemporaryDirectory() as tmp:
 f=Path(tmp)/'scope.c';f.write_text(prefix+boundary+entries+main);exe=Path(tmp)/'scope'
 subprocess.run(['cc','-std=c11','-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer',str(f),'-o',str(exe)],check=True)
 r=subprocess.run([str(exe)],capture_output=True,text=True)
 if r.returncode: raise RuntimeError(r.stdout+r.stderr)
 result=json.loads(r.stdout);result.update(source_sha256=hashlib.sha256(raw).hexdigest(),unarmed_all_blocks_rejected=True,device_writes=False,hardware_qualified=False)
 print(json.dumps(result))
