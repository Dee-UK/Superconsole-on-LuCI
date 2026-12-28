#!/usr/bin/env python3
"""Qualify full IPv4 TCP staging bytes against pinned private C declarations."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

base=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=Path,required=True);args=p.parse_args()
lock=json.loads((base/'mdma/entry-layout.lock.json').read_text())['private-reference']
raw=(args.reference/lock['file']).read_bytes()
if hashlib.sha256(raw).hexdigest()!=lock['sha256']:raise ValueError('private layout source differs')
s=raw.decode();start=s.index('#if defined(CONFIG_HNAT_V2)',s.index('struct MDMA_txdmad'));decl=s[start:s.index('struct ps_entry',start)]
if hashlib.sha256(decl.encode()).hexdigest()!=lock['declarations-sha256']:raise ValueError('declaration slice differs')
mib_start=s.index('#if defined(CONFIG_HNAT_V1)\nstruct mib_entry');decl += s[mib_start:s.index('struct foe_pri_key',mib_start)]
fdb=(args.reference/'hw_nat/foe_fdb.c').read_text()
if hashlib.sha256(fdb.encode()).hexdigest()!='8101545777de3b466fa4f5cebb61d8e8a54698c8b831a8dfb528abd64de1eb55':raise ValueError('private hash/counter source differs')
def function(text,name):
 start=text.index('void '+name+'(') if 'void '+name+'(' in text else text.index('u32 '+name+'(')
 pos=text.index('{',start);level=1;end=pos+1
 while level:
  level += (text[end]=='{')-(text[end]=='}');end+=1
 return text[start:end]
oracle=function(fdb,'ppe_mib_dump_ppe0')+'\n'+function(fdb,'get_hash_ipv4')
pre=r'''
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint32_t u32;typedef uint64_t u64;typedef uint16_t __be16;
struct net_device;
#define __packed __attribute__((packed))
'''
oracle_prefix=r'''
static u32 oracle_words[4];
#define MIB_SER_CR 0
#define MIB_SER_R0 1
#define MIB_SER_R1 2
#define MIB_SER_R2 3
#define MIB_SER_R3 4
#define wmb() ((void)0)
static void reg_write(unsigned reg,u32 value){(void)reg;(void)value;}
static u32 reg_read(unsigned reg){return reg?oracle_words[reg-1]:0;}
#define FOE_4TB_SIZ 32768
#define DFL_FOE_HASH_MODE 1
#define debug_level 0
#define pr_info(...) ((void)0)
'''
body=r'''
_Static_assert(sizeof(struct foe_entry)==96,"source stride");
_Static_assert(sizeof(struct mib_entry)==16,"source MIB stride");
_Static_assert(offsetof(struct _ipv4_hnapt,vlan1)==44,"L2 offset");
_Static_assert(offsetof(struct _ipv4_hnapt,minfo)==64,"MDMA offset");
int main(void){
 unsigned cases=0;u32 seed=0x1234abcd;
 const struct mtk_ppe_profile *profile=FORMAT==1?&mtk_ppe_profile_mt6890:&mtk_ppe_profile_mt6990;
 for(unsigned n=0;n<8192;n++){
  struct mtk_ppe_ipv4_rule r={0};struct foe_entry expected={0};u8 actual[112],want[112];
  seed=seed*1664525U+1013904223U;r.original.src=seed;r.original.dst=seed^0x98abcdef;
  r.original.sport=seed>>16;r.original.dport=seed;
  r.translated.src=~seed;r.translated.dst=seed^0x76543210;
  r.translated.sport=seed^0x4321;r.translated.dport=(seed>>8)^0x89ab;
  bool modem=n&1;int port=1+(n>>1&1);r.ingress_port=modem?port:10;r.egress_port=modem?10:port;
  r.dsa_port_mask=n&8?1U<<(n%8):0;
  r.channel=modem?(int)(n%32):-1;r.vlan=!modem&&(n&4)?(int)(n%4095):-1;r.dscp=n;if(r.dsa_port_mask)r.vlan=-1;
  for(unsigned i=0;i<6;i++){r.source_mac[i]=i?seed>>(4*i):2;r.dest_mac[i]=i?(seed>>(3*i))^0x5a:6;}
  struct _ipv4_hnapt *e=&expected.ipv4_hnapt;e->bfib1.state=1;e->bfib1.ttl=1;e->bfib1.cah=1;
#if FORMAT==2
  e->bfib1.sp=r.ingress_port;
#endif
  e->sip=r.original.src;e->dip=r.original.dst;e->sport=r.original.sport;e->dport=r.original.dport;
  e->new_sip=r.translated.src;e->new_dip=r.translated.dst;e->new_sport=r.translated.sport;e->new_dport=r.translated.dport;
  e->iblk2.dscp=r.dscp;e->iblk2.mibf=1;e->iblk2.fdr_en=1;e->iblk2.acnt=r.egress_port;
  e->iblk2.dp=r.egress_port&7;
#if FORMAT==1
  e->iblk2.dp1=r.egress_port>>3;
#else
  e->iblk2.dp=r.egress_port;
#endif
  if(modem)e->minfo=(1U<<15)|(r.channel<<4);
  if(r.vlan>=0){e->bfib1.vlan_layer=1;e->bfib1.vpm=1;e->vlan1=r.vlan;}
  e->etype=0x0800;
  if(r.dsa_port_mask&&!modem){e->bfib1.vlan_layer=1;e->bfib1.vpm=0;e->etype=r.dsa_port_mask;}
  for(unsigned i=0;i<4;i++){e->smac_hi[3-i]=r.source_mac[i];e->dmac_hi[3-i]=r.dest_mac[i];}
  e->smac_lo[1]=r.source_mac[4];e->smac_lo[0]=r.source_mac[5];e->dmac_lo[1]=r.dest_mac[4];e->dmac_lo[0]=r.dest_mac[5];
  for(unsigned align=0;align<8;align++){
   memset(actual,0xa5,sizeof(actual));memcpy(want,actual,sizeof(actual));memcpy(want+align,&expected,96);
   assert(!mtk_ppe_ipv4_prepare(profile,&r,actual+align,96));assert(!memcmp(actual,want,sizeof(actual)));cases++;
  }
  /* The real bound-header declaration is a separate timestamp/state oracle. */
  expected.bfib1.state=2;expected.bfib1.time_stamp=seed&((1U<<profile->timestamp_bits)-1);
  assert(mtk_ppe_ipv4_bind_word(profile,want+7,seed)==expected.ipv4_hnapt.info_blk1);cases++;
  u32 words[4]={seed,~seed,seed^0x5abcdef0,seed^0x98a76543};u64 bytes,packets;
  mtk_ppe_mib_decode(profile,words,&bytes,&packets);
  memcpy(oracle_words,words,sizeof(words));u64 source_bytes,source_packets;
  ppe_mib_dump_ppe0(n,&source_packets,&source_bytes);
  assert(bytes==source_bytes&&packets==source_packets);cases++;
  assert(mtk_ppe_ipv4_hash(&r.original)==(get_hash_ipv4(r.original.src,r.original.dst,r.original.sport,r.original.dport)&(MTK_PPE_NATIVE_ENTRIES-1)));cases++;
 }
 struct mtk_ppe_ipv4_rule r={.ingress_port=1,.egress_port=10,.channel=7,.vlan=-1};u8 data[96],before[96];memset(data,0xab,96);memcpy(before,data,96);
 for(int channel=-1;channel<34;channel++)if(channel<0||channel>=32){r.channel=channel;assert(mtk_ppe_ipv4_prepare(profile,&r,data,96)==-ERANGE&&!memcmp(data,before,96));cases++;}r.channel=7;
 for(unsigned size=0;size<128;size++)if(size!=96){assert(mtk_ppe_ipv4_prepare(profile,&r,data,size)==-EINVAL&&!memcmp(data,before,96));cases++;}
 for(unsigned port=0;port<16;port++)if(port!=1&&port!=2){r.ingress_port=port;assert(mtk_ppe_ipv4_prepare(profile,&r,data,96)==-EOPNOTSUPP&&!memcmp(data,before,96));cases++;}
 printf("PASS: format %d, %u full IPv4 TCP source-declaration cases; NAT tuples, L2/VLAN/MDMA, bound timestamps, counters, alignment and unchanged errors; no hardware\n",FORMAT,cases);
}
'''
with tempfile.TemporaryDirectory(prefix='sc-ppe-ipv4-') as temp:
 root=Path(temp);inc=root/'include/linux';inc.mkdir(parents=True)
 (inc/'errno.h').write_text('#if defined(__linux__)\n#include_next <linux/errno.h>\n#else\n#include <sys/errno.h>\n#endif\n')
 (inc/'types.h').write_text('');(inc/'string.h').write_text('#include <string.h>\n')
 (inc/'etherdevice.h').write_text('#define ETH_ALEN 6\n#define ETH_P_IP 0x0800\nstatic bool is_valid_ether_addr(const u8 *a){u8 any=0;for(unsigned i=0;i<6;i++)any|=a[i];return any&&!(a[0]&1);}\n')
 (inc/'unaligned.h').write_text('''#ifndef TEST_UNALIGNED
#define TEST_UNALIGNED
static __attribute__((unused)) u16 get_unaligned_le16(const void *p){const u8 *b=p;return (u16)b[0]|(u16)b[1]<<8;}
static u32 get_unaligned_le32(const void *p){const u8 *b=p;return (u32)b[0]|(u32)b[1]<<8|(u32)b[2]<<16|(u32)b[3]<<24;}
static u32 get_unaligned_be32(const void *p){const u8 *b=p;return (u32)b[3]|(u32)b[2]<<8|(u32)b[1]<<16|(u32)b[0]<<24;}
static u16 get_unaligned_be16(const void *p){const u8 *b=p;return (u16)b[1]|(u16)b[0]<<8;}
static void put_unaligned_le32(u32 v,void *p){u8 *b=p;for(unsigned i=0;i<4;i++)b[i]=v>>(8*i);}
static void put_unaligned_le16(u16 v,void *p){u8 *b=p;b[0]=v;b[1]=v>>8;}
#endif
''')
 (inc/'mtk_ppe_mdma_path.h').write_text('#define MTK_PPE_MDMA_MODEM_TYPE 0\n#define MTK_PPE_MDMA_CHANNELS_MAX 32\n')
 for name in ['mtk_ppe_mdma_tx.h','mtk_ppe_mdma_entry.h']:(inc/name).write_bytes((base/'mdma'/name).read_bytes())
 for name in ['mtk_ppe_profile.h','mtk_ppe_ipv4.h']:(inc/name).write_bytes((base/'core'/name).read_bytes())
 flags=['-std=gnu11','-Wall','-Wextra','-Werror','-Wno-misleading-indentation','-fsanitize=address,undefined','-fno-omit-frame-pointer','-g','-I'+str(root/'include')]
 env=dict(os.environ,ASAN_OPTIONS=('detect_leaks=1' if sys.platform.startswith('linux') else 'detect_leaks=0')+':abort_on_error=1',UBSAN_OPTIONS='halt_on_error=1')
 for fmt in [1,2]:
  src=root/'test.c';exe=root/'test';src.write_text(pre+'\n#define CONFIG_HNAT_V'+str(fmt)+' 1\n#define FORMAT '+str(fmt)+'\n'+decl+oracle_prefix+oracle+'\n#include <linux/mtk_ppe_ipv4.h>\n'+body)
  subprocess.run([os.environ.get('CC','cc'),*flags,str(src),'-o',str(exe)],check=True);subprocess.run([str(exe)],check=True,env=env,timeout=30)
  clean=(inc/'mtk_ppe_ipv4.h').read_text()
  controls={'wrong-L2-word':('entry + 48','entry + 52'),'wrong-hash-ways':('hash << 2','hash << 1'),'wrong-MIB-high-word':('words[1] & 0xffff','words[1] & 0xff')}
  for name,(before,after) in controls.items():
   if name=='wrong-MIB-high-word' and fmt==2:continue
   if before not in clean:raise ValueError('negative-control context differs: '+name)
   (inc/'mtk_ppe_ipv4.h').write_text(clean.replace(before,after))
   subprocess.run([os.environ.get('CC','cc'),*flags,str(src),'-o',str(exe)],check=True)
   result=subprocess.run([str(exe)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
   if not result.returncode:raise ValueError('negative control escaped: '+name)
   (inc/'mtk_ppe_ipv4.h').write_text(clean)
  print('PASS: source-oracle mutation controls rejected, format',fmt)

