#!/usr/bin/env python3
"""Compare staging-buffer placement with the exact private source C declarations.

Scalar values use the separately source-qualified, hash-pinned encoder. This
gate independently qualifies placement, type/state decoding and nonmutation on
errors, not the encoder a second time or any hardware/table ownership.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

base = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--reference', type=Path, required=True)
parser.add_argument('--golden-output', type=Path)
args = parser.parse_args()
lock = json.loads((base / 'mdma/entry-layout.lock.json').read_text())
txlock = json.loads((base / 'mdma/tx-format.lock.json').read_text())
private = lock['private-reference']
raw = (args.reference / private['file']).read_bytes()
if hashlib.sha256(raw).hexdigest() != private['sha256']:
    raise ValueError('entry layout source differs')
text = raw.decode()
start = text.index('#if defined(CONFIG_HNAT_V2)', text.index('struct MDMA_txdmad'))
decl = text[start:text.index('struct ps_entry', start)]
if hashlib.sha256(decl.encode()).hexdigest() != private['declarations-sha256']:
    raise ValueError('entry declaration boundary differs')
header = (base / 'mdma/mtk_ppe_mdma_entry.h').read_bytes()
tx = (base / 'mdma/mtk_ppe_mdma_tx.h').read_bytes()
if hashlib.sha256(header).hexdigest() != lock['owned-header-sha256'] or hashlib.sha256(tx).hexdigest() != txlock['owned-header-sha256']:
    raise ValueError('owned entry or scalar formatter differs')
path = (base / 'ccmni/mtk_ppe_mdma_path.h').read_bytes()
if hashlib.sha256(path).hexdigest() != json.loads((base / 'ccmni/source.lock.json').read_text())['header-sha256']:
    raise ValueError('path contract differs')
prefix = r'''
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint32_t u32;typedef uint16_t __be16;
struct net_device;
'''
body = r'''
_Static_assert(sizeof(struct foe_entry)==96,"actual source stride");
_Static_assert(_Alignof(struct foe_entry)==4,"actual source alignment");
_Static_assert(offsetof(struct _ipv4_hnapt,info_blk2)==16,"source IPv4 IB2");
_Static_assert(offsetof(struct _ipv4_hnapt,minfo)==64,"source IPv4 MINFO");
_Static_assert(offsetof(struct _ipv4_hnapt,winfo)==66,"source IPv4 WINFO");
_Static_assert(offsetof(struct _ipv6_5t_route,info_blk2)==56,"source IPv6 IB2");
_Static_assert(offsetof(struct _ipv6_5t_route,minfo)==80,"source IPv6 MINFO");
_Static_assert(offsetof(struct _ipv6_5t_route,winfo)==82,"source IPv6 WINFO");
static unsigned cases;
static void unchanged(struct foe_entry *entry,int format,size_t bytes,int type,int channel,int ring,int error) {
 struct foe_entry before=*entry;
 assert(mtk_ppe_mdma_patch_staging_entry(format,entry,bytes,type,channel,ring)==error);
 assert(!memcmp(&before,entry,sizeof(before)));cases++;
}
int main(void) {
 u32 random=0x12345678;
 for(unsigned seed=0;seed<128;seed++)for(int family=0;family<2;family++)
 for(unsigned state=0;state<2;state++)for(int channel=0;channel<32;channel++) {
  struct foe_entry original,expected;unsigned char guarded[112],wanted[112];
  for(unsigned i=0;i<sizeof(original);i++) {random=random*1664525U+1013904223U;((u8 *)&original)[i]=random>>24;}
  original.bfib1.pkt_type=family?5:0;original.bfib1.state=state;expected=original;
  struct mtk_ppe_mdma_tx_words words;
  u32 ib2=family?original.ipv6_5t_route.info_blk2:original.ipv4_hnapt.info_blk2;
  assert(!mtk_ppe_mdma_tx_encode(FORMAT,ib2,0,channel,0,&words));
  if(family) {expected.ipv6_5t_route.info_blk2=words.ib2;expected.ipv6_5t_route.minfo=words.minfo;expected.ipv6_5t_route.winfo=words.winfo;}
  else {expected.ipv4_hnapt.info_blk2=words.ib2;expected.ipv4_hnapt.minfo=words.minfo;expected.ipv4_hnapt.winfo=words.winfo;}
#ifdef SC_ENTRY_VECTORS
  if(seed==0&&(channel==0||channel==7||channel==31)) {
   printf("VECTOR %d %d ",FORMAT,channel);
   for(unsigned i=0;i<96;i++){printf("%02x",((u8 *)&original)[i]);}printf(" ");
   for(unsigned i=0;i<96;i++){printf("%02x",((u8 *)&expected)[i]);}printf("\n");
  }
#endif
  for(unsigned alignment=0;alignment<8;alignment++) {
   memset(guarded,0xa5,sizeof(guarded));memset(wanted,0xa5,sizeof(wanted));
   memcpy(guarded+alignment,&original,96);memcpy(wanted+alignment,&expected,96);
   assert(!mtk_ppe_mdma_patch_staging_entry(FORMAT,guarded+alignment,96,0,channel,0));
   assert(!memcmp(guarded,wanted,sizeof(guarded)));cases++;
  }
 }
 for(unsigned kind=0;kind<TYPES;kind++)for(unsigned state=0;state<4;state++) {
  struct foe_entry entry={0};entry.bfib1.pkt_type=kind;entry.bfib1.state=state;
  if(state>=2)unchanged(&entry,FORMAT,96,0,0,0,-EBUSY);
  else if(kind!=0&&kind!=5)unchanged(&entry,FORMAT,96,0,0,0,-EOPNOTSUPP);
 }
 struct foe_entry entry={0};
 for(unsigned bytes=0;bytes<129;bytes++)if(bytes!=96)unchanged(&entry,FORMAT,bytes,0,0,0,-EINVAL);
 for(int format=-3;format<7;format++)if(format!=1&&format!=2)unchanged(&entry,format,96,0,0,0,-EOPNOTSUPP);
 for(int channel=-1024;channel<=1024;channel++)if(channel<0||channel>=32)unchanged(&entry,FORMAT,96,0,channel,0,-ERANGE);
 for(int type=-1;type<256;type++)if(type)unchanged(&entry,FORMAT,96,type,0,0,-EOPNOTSUPP);
 for(int ring=-1;ring<8;ring++)if(ring)unchanged(&entry,FORMAT,96,0,0,ring,-EOPNOTSUPP);
 assert(mtk_ppe_mdma_patch_staging_entry(FORMAT,NULL,96,0,0,0)==-EINVAL);cases++;
 printf("PASS: format %d, %u source-layout staging cases; 96-byte comparisons, eight alignments, packet/state bounds and unchanged errors; no hardware\n",FORMAT,cases);
 return 0;
}
'''
vectors=[]
with tempfile.TemporaryDirectory(prefix='sc-foe-entry-') as temporary:
    root = Path(temporary); inc = root / 'include/linux'; inc.mkdir(parents=True)
    (inc / 'errno.h').write_text('#if defined(__linux__)\n#include_next <linux/errno.h>\n#else\n#include <sys/errno.h>\n#endif\n')
    (inc / 'types.h').write_text('')
    # No path operations are executed by this placement gate.
    constants = [line for line in path.decode().splitlines() if line.startswith(('#define MTK_PPE_MDMA_MODEM_TYPE ', '#define MTK_PPE_MDMA_CHANNELS_MAX '))]
    if len(constants) != 2: raise ValueError('path constants differ')
    (inc / 'mtk_ppe_mdma_path.h').write_text('\n'.join(constants)+'\n')
    (inc / 'mtk_ppe_mdma_tx.h').write_bytes(tx)
    (inc / 'mtk_ppe_mdma_entry.h').write_bytes(header)
    (inc / 'unaligned.h').write_text('''static u32 get_unaligned_le32(const void *p){const u8 *b=p;return (u32)b[0]|(u32)b[1]<<8|(u32)b[2]<<16|(u32)b[3]<<24;}
static void put_unaligned_le32(u32 v,void *p){u8 *b=p;for(unsigned i=0;i<4;i++)b[i]=v>>(8*i);}
static void put_unaligned_le16(u16 v,void *p){u8 *b=p;b[0]=v;b[1]=v>>8;}
''')
    flags = ['-std=gnu11','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-fno-omit-frame-pointer','-g','-I'+str(root/'include')]
    env = dict(os.environ, ASAN_OPTIONS='detect_leaks=' + ('1' if sys.platform.startswith('linux') else '0') + ':abort_on_error=1', UBSAN_OPTIONS='halt_on_error=1')
    for fmt in (1,2):
        code = ('#define SC_ENTRY_VECTORS 1\n' if args.golden_output else '') + prefix + '#define CONFIG_HNAT_V'+str(fmt)+' 1\n' + decl + '\n#include <linux/mtk_ppe_mdma_entry.h>\n' + body.replace('FORMAT', str(fmt)).replace('TYPES', '8' if fmt==1 else '32')
        src,exe = root/'entry.c',root/'entry'
        src.write_text(code)
        subprocess.run([os.environ.get('CC','cc'),*flags,str(src),'-o',str(exe)],check=True)
        result=subprocess.run([str(exe)],check=True,env=env,stdout=subprocess.PIPE,text=True)
        for line in result.stdout.splitlines():
            if line.startswith('VECTOR '):
                _,f,ch,before,after=line.split();vectors.append({'format':int(f),'channel':int(ch),'before':before,'after':after})
            else:print(line)
        controls = {'wrong-ipv4-placement':('ib2_offset = 16;', 'ib2_offset = 20;')}
        if fmt==2: controls['narrow-packet-type-alias']=('type_mask = 31;', 'type_mask = 7;')
        for name,(old,new) in controls.items():
            changed=header.decode().replace(old,new,1)
            if changed==header.decode(): raise ValueError('entry regression control context differs')
            (inc/'mtk_ppe_mdma_entry.h').write_text(changed)
            subprocess.run([os.environ.get('CC','cc'),*flags,str(src),'-o',str(exe)],check=True)
            result=subprocess.run([str(exe)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env)
            if result.returncode==0:raise ValueError('entry regression escaped: '+name)
        (inc/'mtk_ppe_mdma_entry.h').write_bytes(header)
    print('PASS: wrong placement and packet-type alias regression controls rejected')

if args.golden_output:
    if len(vectors)!=24:raise ValueError('entry vector coverage differs')
    args.golden_output.write_text(json.dumps({'version':1,'scope':'Synthetic source-C member-placement vectors using the independently pinned/source-qualified scalar encoder; not hardware traces','entry-lock-sha256':hashlib.sha256((base/'mdma/entry-layout.lock.json').read_bytes()).hexdigest(),'vectors':vectors},indent=2)+'\n')
