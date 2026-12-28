#!/usr/bin/env python3
"""Check owned destination formatting; optionally execute exact private source oracles.

Only scalar fields/bitfield declarations are tested, not complete FOE structure
layout, hardware ring ownership, forwarding or a provider. Vendor source is never
written to Git or emitted as a release artifact by this test.
"""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

BASE=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=Path);p.add_argument('--golden-output',type=Path);a=p.parse_args()
if a.golden_output and not a.reference:p.error('golden extraction requires exact private source')
lock=json.loads((BASE/'mdma/tx-format.lock.json').read_text());header=(BASE/'mdma/mtk_ppe_mdma_tx.h').read_bytes()
if hashlib.sha256(header).hexdigest()!=lock['owned-header-sha256']:raise ValueError('owned destination formatter differs')
fn=runpy.run_path(str(BASE.parents[1]/'mt6890/tests/source_tools.py'))['function']
model=ast.parse((BASE/'tests/check_mdma_path.py').read_text())
declarations=next(ast.literal_eval(n.value) for n in model.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='declarations' for t in n.targets))
profiles={}
for fmt,soc,kind in [(1,'mt6890','v1-extended'),(2,'mt6990','v2')]:
    profile=json.loads((BASE.parents[1]/soc/'ppe/mdma-format.json').read_text())
    if profile['contract-version']!=1 or profile['format']!=kind or profile['activation-qualified']:
        raise ValueError('candidate SoC format profile differs')
    profiles[fmt]=profile['selector']
oracles={}
if a.reference:
    for n,digest in lock['private-reference']['files'].items():
        if hashlib.sha256((a.reference/n).read_bytes()).hexdigest()!=digest:raise ValueError('destination source oracle differs: '+n)
    source=(a.reference/'hw_nat/hnat_common.c').read_text();decls=re.findall(r'struct _info_blk2 \{.*?\n\};',(a.reference/'hw_nat/foe_fdb.h').read_text(),re.S)
    if len(decls)!=2:raise ValueError('source IB2 declarations differ')
    for key,text in [('v2',decls[0]),('v1-extended',decls[1])]:
        if hashlib.sha256(text.encode()).hexdigest()!=lock['ib2-declarations'][key]:raise ValueError('IB2 oracle differs')
    functions=''
    for name,digest in lock['functions'].items():
        text=fn(source,name)
        if hashlib.sha256(text.encode()).hexdigest()!=digest:raise ValueError('source function oracle differs')
        functions+=text+'\n'
    for fmt,decl in [(1,decls[1]),(2,decls[0])]:
        oracles[fmt]=('#define CONFIG_HNAT_V1 1\n' if fmt==1 else '#define CONFIG_HNAT_V2 1\n')+decl+r'''
struct route {struct _info_blk2 iblk2;u16 minfo,winfo;};
struct foe_entry {struct route ipv4_hnapt,ipv6_3t_route;bool ipv6;};
struct sk_buff {u32 mark;int ntype,channel;};
struct pkt_parse_result {bool is_mcast;};
#define BIT(n) (1U<<(n))
#define HNAT_QDMA 1
#define HNAT_MCAST 2
#define HNAT_IPV6 4
#define WIFI_HNAT 8
#define GDMA1_PSE_PORT 1
#define GDMA2_PSE_PORT 2
#define WDMA0_PSE_PORT 8
#define WDMA1_PSE_PORT 9
#define WDMA2_PSE_PORT 13
#define MDMA_PSE_PORT 10
#define IS_IPV4_GRP(e) (!(e)->ipv6)
#define IS_IPV6_GRP(e) ((e)->ipv6)
#define FOE_MINFO_NTYPE(s) ((s)->ntype)
#define FOE_MINFO_CHID(s) ((s)->channel)
#define pr_notice(...) ((void)0)
static int debug_level,md_qos_enable;
static unsigned fe_feature=HNAT_QDMA|HNAT_IPV6;
static void set_ppe_qid(struct sk_buff *s,struct foe_entry *e){(void)s;(void)e;abort();}
static void set_eth_fqos(struct sk_buff *s,struct foe_entry *e,...){(void)s;(void)e;abort();}
_Static_assert(sizeof(struct _info_blk2)==4,"actual source IB2 word");
'''+functions+r'''
static void oracle(u32 seed,int channel,bool ipv6,struct mtk_ppe_mdma_tx_words *out){
 struct foe_entry entry={.ipv6=ipv6};struct route *r=ipv6?&entry.ipv6_3t_route:&entry.ipv4_hnapt;
 struct sk_buff skb={.channel=channel};struct pkt_parse_result parsed={0};
 memcpy(&r->iblk2,&seed,4);r->minfo=0xffff;r->winfo=0xffff;
 set_modem_info(&skb,&entry,0,&parsed);memcpy(&out->ib2,&r->iblk2,4);out->minfo=r->minfo;out->winfo=r->winfo;
}
'''
# Default public tests use only reviewed derivative vectors, never a second copy
# of the encoder's mask logic as their oracle.
golden_path=BASE/'mdma/tx-format-vectors.json'
golden=json.loads(golden_path.read_text()) if golden_path.exists() else None
if not oracles and golden is None:raise ValueError('source oracle or derived vectors required')
if golden is not None and golden['source-lock-sha256']!=hashlib.sha256((BASE/'mdma/tx-format.lock.json').read_bytes()).hexdigest():raise ValueError('derived vectors source lock differs')
prefix=r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint16_t __be16;typedef uint32_t u32;
struct net_device;
'''
outputs=[];bodies={}
with tempfile.TemporaryDirectory(prefix='sc-ppe-mdma-tx-') as temporary:
    root=Path(temporary);inc=root/'include/linux';inc.mkdir(parents=True)
    # glibc errno.h itself imports linux/errno.h; avoid a recursive empty shim.
    (inc/'errno.h').write_text('#if defined(__linux__)\n#include_next <linux/errno.h>\n#else\n#include <sys/errno.h>\n#endif\n');(inc/'types.h').write_text('')
    (inc/'string.h').write_text('#include <string.h>\n');(inc/'netdevice.h').write_text('#ifndef MODEL_NETDEV_H\n#define MODEL_NETDEV_H\n'+declarations+'\n#endif\n')
    (inc/'mtk_ppe_mdma_path.h').write_bytes((BASE/'ccmni/mtk_ppe_mdma_path.h').read_bytes());(inc/'mtk_ppe_mdma_tx.h').write_bytes(header)
    for fmt in (1,2):
        body=prefix+'\n#include <linux/mtk_ppe_mdma_tx.h>\n_Static_assert(MTK_PPE_MDMA_TX_CONTRACT_VERSION==1,"destination contract version");\n'+oracles.get(fmt,'')
        body+=r'''
static unsigned cases;
static void failure(int format,int type,int channel,int ring,int error){
 struct mtk_ppe_mdma_tx_words out;memset(&out,0xa5,sizeof(out));
 assert(mtk_ppe_mdma_tx_encode(format,0xffffffff,type,channel,ring,&out)==error);
 struct mtk_ppe_mdma_tx_words zero={0};assert(!memcmp(&out,&zero,sizeof(out)));cases++;
}
int main(void){
 const int fmt=FORMAT;
 assert(mtk_ppe_mdma_tx_encode(fmt,0,0,0,0,NULL)==-EINVAL);cases++;
 for(int n=-1;n<=256;n++)if(n)failure(fmt,n,7,0,-EOPNOTSUPP);
 for(int ch=-1024;ch<=1024;ch++)if(ch<0||ch>=32)failure(fmt,0,ch,0,-ERANGE);
 for(int ring=-1;ring<=8;ring++)if(ring)failure(fmt,0,7,ring,-EOPNOTSUPP);
 for(int bad=-8;bad<9;bad++)if(bad!=1&&bad!=2)failure(bad,0,7,0,-EOPNOTSUPP);
'''.replace('FORMAT',profiles[fmt])
        if fmt in oracles:
            body+=r'''
 u32 seed=0x12345678;
 for(unsigned i=0;i<2048;i++){
  seed=seed*1664525U+1013904223U;
  for(int ch=0;ch<32;ch++)for(int ipv6=0;ipv6<2;ipv6++){
   struct mtk_ppe_mdma_tx_words got,expected;
   assert(!mtk_ppe_mdma_tx_encode(fmt,seed,0,ch,0,&got));oracle(seed,ch,ipv6,&expected);
   assert(got.ib2==expected.ib2&&got.minfo==expected.minfo&&got.winfo==expected.winfo);cases++;
  }
 }
 const u32 seeds[]={0,0xffffffff,0x01020304,0x80000000,0x00010000};
 for(unsigned i=0;i<sizeof(seeds)/sizeof(seeds[0]);i++)for(int ch=0;ch<32;ch+=7){
  struct mtk_ppe_mdma_tx_words expected;oracle(seeds[i],ch,false,&expected);
  printf("VECTOR %d %u %d %u %u %u\n",fmt,seeds[i],ch,expected.ib2,expected.minfo,expected.winfo);
 }
'''
        else:
            rows=[r for r in golden['vectors'] if r['format']==fmt]
            if len(rows)!=25:raise ValueError('public vector coverage differs')
            for r in rows:
                body+=f'{{struct mtk_ppe_mdma_tx_words out;assert(!mtk_ppe_mdma_tx_encode(fmt,{r["seed"]}U,0,{r["channel"]},0,&out));assert(out.ib2=={r["ib2"]}U&&out.minfo=={r["minfo"]}U&&out.winfo=={r["winfo"]});cases++;}}\n'
        body+='printf("PASS: format %d, %u cases; scalar formatter only, no hardware\\n",fmt,cases);return 0;}\n'
        bodies[fmt]=body
        src=root/f'test{fmt}.c';src.write_text(body);exe=root/f'test{fmt}'
        compiler=os.environ.get('CC','cc');flags=['-std=gnu11','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-pthread','-fsanitize=address,undefined','-fno-omit-frame-pointer','-g','-I'+str(root/'include')]
        subprocess.run([compiler,*flags,str(src),'-o',str(exe)],check=True)
        result=subprocess.run([str(exe)],text=True,stdout=subprocess.PIPE,check=True,timeout=30,env=dict(os.environ,ASAN_OPTIONS=('detect_leaks=1' if sys.platform.startswith('linux') else 'detect_leaks=0')+':abort_on_error=1',UBSAN_OPTIONS='halt_on_error=1'))
        for line in result.stdout.splitlines():
            if line.startswith('VECTOR '):
                f,s,c,ib,mi,wi=map(int,line.split()[1:]);outputs.append(dict(format=f,seed=s,channel=c,ib2=ib,minfo=mi,winfo=wi))
            else:print(line)
    controls={
        'receive-marker-confusion':('words->minfo = (1U << 15)','words->minfo = (1U << 0)'),
        'extended-port-alias':('value = (2U << 5) | (1U << 14) |','value = (2U << 5) |'),
        'unowned-channel-namespace':('channel >= MTK_PPE_MDMA_CHANNELS_MAX','channel >= 256'),
    }
    for name,(before,after) in controls.items():
        changed=header.decode().replace(before,after,1)
        if changed==header.decode():raise ValueError('destination negative control context differs')
        (inc/'mtk_ppe_mdma_tx.h').write_text(changed)
        src=root/(name+'.c');src.write_text(bodies[1]);exe=root/name
        subprocess.run([compiler,*flags,str(src),'-o',str(exe)],check=True)
        result=subprocess.run([str(exe)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
        if result.returncode==0:raise ValueError('destination regression escaped: '+name)
    (inc/'mtk_ppe_mdma_tx.h').write_bytes(header)
    print('PASS: receive-marker, extended-port and channel-namespace negative controls rejected')
    if a.golden_output:
        a.golden_output.write_text(json.dumps({'version':1,'scope':'Reviewed scalar values derived from exact private source functions/declarations; no board/unit data','source-lock-sha256':hashlib.sha256((BASE/'mdma/tx-format.lock.json').read_bytes()).hexdigest(),'vectors':outputs},indent=2)+'\n')
