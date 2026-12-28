#!/usr/bin/env python3
"""Public synthetic vectors derived from the separately qualified private oracle."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

base = Path(__file__).resolve().parents[1]
vectors = json.loads((base / 'mdma/entry-layout-vectors.json').read_text())
lock_raw = (base / 'mdma/entry-layout.lock.json').read_bytes()
lock = json.loads(lock_raw)
header = (base / 'mdma/mtk_ppe_mdma_entry.h').read_bytes()
tx = (base / 'mdma/mtk_ppe_mdma_tx.h').read_bytes()
if (vectors['version'] != 1 or len(vectors['vectors']) != 24
        or vectors['entry-lock-sha256'] != hashlib.sha256(lock_raw).hexdigest()
        or lock['owned-header-sha256'] != hashlib.sha256(header).hexdigest()
        or hashlib.sha256(tx).hexdigest() != json.loads((base / 'mdma/tx-format.lock.json').read_text())['owned-header-sha256']):
    raise ValueError('entry vectors or source lock differ')
constants = [line for line in (base / 'ccmni/mtk_ppe_mdma_path.h').read_text().splitlines()
             if line.startswith(('#define MTK_PPE_MDMA_MODEM_TYPE ', '#define MTK_PPE_MDMA_CHANNELS_MAX '))]
if len(constants) != 2:
    raise ValueError('path constants differ')
code = r'''
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint32_t u32;
#include <linux/mtk_ppe_mdma_entry.h>
struct vector {int format,channel;u8 before[96],after[96];};
static const struct vector vectors[]={
'''
for row in vectors['vectors']:
    before, after = bytes.fromhex(row['before']), bytes.fromhex(row['after'])
    if row['format'] not in (1, 2) or type(row['channel']) is not int or not 0<=row['channel']<32 or len(before) != 96 or len(after) != 96:
        raise ValueError('invalid public entry vector')
    code += '{' + str(row['format']) + ',' + str(row['channel']) + ',{' + ','.join(map(str, before)) + '},{' + ','.join(map(str, after)) + '}},\n'
code += r'''
};
int main(void){
 unsigned cases=0;
 for(unsigned i=0;i<sizeof(vectors)/sizeof(vectors[0]);i++){
  const struct vector *v=&vectors[i];unsigned char data[112],wanted[112];
  int channel=v->channel;
  for(unsigned align=0;align<8;align++){
   memset(data,0xa5,sizeof(data));memset(wanted,0xa5,sizeof(wanted));
   memcpy(data+align,v->before,96);memcpy(wanted+align,v->after,96);
   assert(!mtk_ppe_mdma_patch_staging_entry(v->format,data+align,96,0,channel,0));
   assert(!memcmp(data,wanted,sizeof(data)));cases++;
  }
  memcpy(data,v->before,96);
  for(unsigned bytes=0;bytes<129;bytes++)if(bytes!=96){
   assert(mtk_ppe_mdma_patch_staging_entry(v->format,data,bytes,0,channel,0)==-EINVAL);
   assert(!memcmp(data,v->before,96));cases++;
  }
  for(int bad=-3;bad<7;bad++)if(bad!=1&&bad!=2){
   assert(mtk_ppe_mdma_patch_staging_entry(bad,data,96,0,channel,0)==-EOPNOTSUPP);
   assert(!memcmp(data,v->before,96));cases++;
  }
 }
 printf("PASS: %u public source-derived staging vector/boundary cases; eight alignments and unchanged failures; no hardware\n",cases);
 return 0;
}
'''
with tempfile.TemporaryDirectory(prefix='sc-public-entry-') as temporary:
    root = Path(temporary); inc = root / 'include/linux'; inc.mkdir(parents=True)
    (inc/'errno.h').write_text('#if defined(__linux__)\n#include_next <linux/errno.h>\n#else\n#include <sys/errno.h>\n#endif\n')
    (inc/'types.h').write_text('')
    (inc/'mtk_ppe_mdma_path.h').write_text('\n'.join(constants)+'\n')
    (inc/'mtk_ppe_mdma_tx.h').write_bytes(tx)
    (inc/'mtk_ppe_mdma_entry.h').write_bytes(header)
    (inc/'unaligned.h').write_text('''static u32 get_unaligned_le32(const void *p){const u8 *b=p;return (u32)b[0]|(u32)b[1]<<8|(u32)b[2]<<16|(u32)b[3]<<24;}
static void put_unaligned_le32(u32 v,void *p){u8 *b=p;for(unsigned i=0;i<4;i++)b[i]=v>>(8*i);}
static void put_unaligned_le16(u16 v,void *p){u8 *b=p;b[0]=v;b[1]=v>>8;}
''')
    src,exe=root/'test.c',root/'test';src.write_text(code)
    flags=['-std=gnu11','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-fno-omit-frame-pointer','-g','-I'+str(root/'include')]
    subprocess.run([os.environ.get('CC','cc'),*flags,str(src),'-o',str(exe)],check=True)
    env=dict(os.environ,ASAN_OPTIONS='detect_leaks='+('1' if sys.platform.startswith('linux') else '0')+':abort_on_error=1',UBSAN_OPTIONS='halt_on_error=1')
    subprocess.run([str(exe)],env=env,check=True)
