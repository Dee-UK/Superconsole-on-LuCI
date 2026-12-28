#!/usr/bin/env python3
"""Run the common snapshot decoder, optionally against a pinned native declaration."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

BASE = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--tree', type=Path)
p.add_argument('--soc', choices=('mt6890', 'mt6990'))
a = p.parse_args()
if bool(a.tree) != bool(a.soc): raise ValueError('tree and SoC required together')
native = ''
if a.tree:
    lock = json.loads((BASE/'mdma/source.lock.json').read_text())
    raw = (a.tree/lock['path']).read_bytes()
    if hashlib.sha256(raw).hexdigest() != lock['sources'][a.soc]['sha256']:
        raise ValueError('native MED descriptor header identity differs')
    native = re.search(r'struct MDMA_RXD_INFO5_T \{.*?\n\};', raw.decode(), re.S)[0]
    native += r'''
static void native_oracle(unsigned entry, unsigned reason, unsigned port, unsigned char *snapshot) {
 struct MDMA_RXD_INFO5_T field={.FOE_ENTRY=entry,.CRSN=reason,.SP=port};
 _Static_assert(sizeof(field)==4,"native INFO5 width differs");
 memcpy(snapshot+16,&field,sizeof(field));
}
'''

code = r'''
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <errno.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint32_t u32;
static uint32_t get_unaligned_le32(const void *p) {
 const unsigned char *b=p;return (uint32_t)b[0]|(uint32_t)b[1]<<8|(uint32_t)b[2]<<16|(uint32_t)b[3]<<24;
}
'''
header = (BASE/'mdma/mtk_ppe_mdma.h').read_text()
code += '\n'.join(line for line in header.splitlines() if not line.startswith('#include'))
code += r'''
static void put_word(unsigned char *p,uint32_t word) {
 for(unsigned n=0;n<4;n++)p[n]=(unsigned char)(word>>(8*n));
}
static void empty(struct mtk_ppe_mdma_hint hint) {assert(!hint.entry&&!hint.reason&&!hint.source_port);}
''' + native + r'''
int main(void) {
 unsigned char storage[48];struct mtk_ppe_mdma_hint hint;
 for(unsigned alignment=0;alignment<8;alignment++) {
  unsigned char *snapshot=storage+alignment;
  for(unsigned entry=0;entry<32768;entry++) {
   memset(storage,0xa5,sizeof(storage));
   /* INFO4 deliberately differs from INFO5. Reserved bits must not become data. */
   put_word(snapshot+12,0xffffffff);put_word(snapshot+16,entry|0xc3838000U);
   hint=(struct mtk_ppe_mdma_hint){99,99,99};
   int ret=mtk_ppe_mdma_decode(snapshot,32,16384,&hint);
   assert(ret==(entry<16384?0:-ERANGE));
   if(ret)empty(hint);else assert(hint.entry==entry&&!hint.reason&&!hint.source_port);
  }
  for(unsigned reason=0;reason<32;reason++)for(unsigned port=0;port<16;port++) {
   put_word(snapshot+16,123|(reason<<18)|(port<<26));
   assert(!mtk_ppe_mdma_decode(snapshot,32,16384,&hint));
   assert(hint.entry==123&&hint.reason==reason&&hint.source_port==port);
''' + (r'''
   native_oracle(123,reason,port,snapshot);
   assert(!mtk_ppe_mdma_decode(snapshot,32,16384,&hint));
   assert(hint.entry==123&&hint.reason==reason&&hint.source_port==port);
''' if native else '') + r'''
  }
 }
 for(size_t length=0;length<65;length++)if(length!=32) {
  hint=(struct mtk_ppe_mdma_hint){99,99,99};
  assert(mtk_ppe_mdma_decode(storage,length,16384,&hint)==-EINVAL);empty(hint);
 }
 assert(mtk_ppe_mdma_decode(storage,SIZE_MAX,16384,&hint)==-EINVAL);empty(hint);
 unsigned sizes[]={0,1,1024,8192,16383,16385,32768,65535,UINT32_MAX};
 for(unsigned i=0;i<sizeof(sizes)/sizeof(sizes[0]);i++) {
  hint=(struct mtk_ppe_mdma_hint){99,99,99};
  assert(mtk_ppe_mdma_decode(storage,32,sizes[i],&hint)==-EINVAL);empty(hint);
 }
 assert(mtk_ppe_mdma_decode(0,32,16384,&hint)==-EINVAL);empty(hint);
 assert(mtk_ppe_mdma_decode(storage,32,16384,0)==-EINVAL);
 return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp)/'mdma.c'; source.write_text(code)
    exe = Path(tmp)/'mdma'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                    str(source), '-o', str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print('PASS: common MDMA snapshot decoder; all 32768 indices and 32 reasons/16 ports at eight alignments; reserved/INFO4 poison, lengths/NULL/table bounds and output clearing; ASan/UBSan' +
      ('; pinned '+a.soc+' native bitfield oracle matches' if native else ''))
