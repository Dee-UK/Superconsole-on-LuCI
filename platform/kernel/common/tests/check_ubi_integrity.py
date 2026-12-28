#!/usr/bin/env python3
import argparse
from pathlib import Path
import re
import subprocess
import tempfile
p=argparse.ArgumentParser();p.add_argument('--tree',type=Path,required=True);a=p.parse_args()
s=(a.tree/'drivers/mtd/ubi/vmt.c').read_text();f=re.search(r'static bool volume_crc_checked\([^;]*?\)\n\{.*?^\}',s,re.S|re.M)[0]
code='''#include <assert.h>
#include <stdbool.h>
#define UBI_STATIC_VOLUME 4
struct ubi_volume { int vol_type; unsigned checked:1,skip_check:1,corrupted:1,upd_marker:1; };
'''+f+'''
int main(void){
 for(int type=3;type<=4;type++)for(unsigned flags=0;flags<16;flags++){
  struct ubi_volume v={.vol_type=type,.checked=flags&1,.skip_check=(flags>>1)&1,.corrupted=(flags>>2)&1,.upd_marker=(flags>>3)&1};
  assert(volume_crc_checked(&v)==(type==4 && flags==1));
 }
 return 0;
}
'''
with tempfile.TemporaryDirectory() as t:
 src=Path(t)/'ubi.c';src.write_text(code);exe=Path(t)/'ubi'
 subprocess.run(['cc','-std=c11','-Wall','-Werror','-fsanitize=address,undefined','-fno-sanitize-recover=all',str(src),'-o',str(exe)],check=True);subprocess.run([str(exe)],check=True)
print('PASS: 32 static/dynamic CRC, skip, corruption and update-marker combinations')
