#!/usr/bin/env python3
"""Execute the actual DMA/PPE backend with sanitizer-backed MMIO/DMA models.

This verifies software ordering, errors and ownership; it does not simulate or
qualify a physical PPE, coherent fabric, reset domain or modem firmware.
"""
import ast
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
base=Path(__file__).resolve().parents[1]
# Reuse the formatter gate's small Linux primitive headers, not another encoder.
model=ast.parse((base/'tests/check_ipv4_source.py').read_text());headers={}
for node in ast.walk(model):
 if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='write_text' and isinstance(node.func.value,ast.BinOp) and isinstance(node.func.value.right,ast.Constant) and len(node.args)==1 and isinstance(node.args[0],ast.Constant):
  headers[node.func.value.right.value]=node.args[0].value
required={'types.h','errno.h','etherdevice.h','string.h','unaligned.h','mtk_ppe_mdma_path.h'}
if not required<=headers.keys():raise ValueError('shared primitive fixture differs')
def owned(name):return re.sub(r'^#include .*\n','',(base/'core'/name).read_text(),flags=re.M)
prefix=r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint32_t u32;typedef uint64_t u64;typedef u32 __le32;typedef u64 dma_addr_t;
#define __iomem
#define current get_current() /* Native Linux task macro namespace. */
#define BIT(n) (1U<<(n))
#define GENMASK(h,l) ((~0U<<(l))&(~0U>>(31-(h))))
#define DMA_BIT_MASK(n) ((1ULL<<(n))-1)
#define lower_32_bits(n) ((u32)(n))
#define GFP_KERNEL 0
#define cpu_to_le32(n) ((u32)(n))
struct device {bool coherent;};struct regmap {int unused;};
#include <linux/mtk_ppe_ipv4.h>
static u32 fe[0x20000/4];static const struct mtk_ppe_profile *profile;
struct allocation {void *ptr;size_t size;dma_addr_t dma;};static struct allocation allocations[12];
static unsigned live,alloc_calls,fail_alloc_at,high_dma_kind;static u64 next_dma;
static unsigned barriers,payload_epoch;static void *payload_target;static const u8 *expected_entry;
static unsigned resets,register_writes,mib_reads,serial_engine;
static bool force_busy,fail_reset,fail_route_enable,mib_timeout,routed;
static u32 counters[2][4];
static void *allocate(size_t bytes,bool dma,dma_addr_t *address){
 alloc_calls++;if(alloc_calls==fail_alloc_at)return NULL;
 void *ptr=calloc(1,bytes);assert(ptr);unsigned i;for(i=0;i<12;i++)if(!allocations[i].ptr)break;assert(i<12);
 dma_addr_t phys=0;
 if(dma){phys=high_dma_kind?(high_dma_kind==1?0xfffff000ULL:1ULL<<33):next_dma;high_dma_kind=0;next_dma+=0x200000;*address=phys;}
 allocations[i]=(struct allocation){ptr,bytes,phys};live++;return ptr;
}
static void deallocate(void *ptr){
 if(!ptr)return;unsigned i;for(i=0;i<12;i++)if(allocations[i].ptr==ptr)break;assert(i<12);
 if(allocations[i].dma)for(unsigned e=0;e<2;e++){
  assert(fe[(profile->ppe_offset[e]+0x220)/4]!=allocations[i].dma);
  assert(fe[(profile->ppe_offset[e]+0x338)/4]!=allocations[i].dma);
 }
 free(ptr);memset(&allocations[i],0,sizeof(allocations[i]));live--;
}
static unsigned long *bitmap_zalloc(unsigned n,int flags){(void)flags;return allocate((n+63)/64*sizeof(unsigned long),false,NULL);}
static void bitmap_free(void *p){deallocate(p);}
static void bitmap_zero(unsigned long *p,unsigned n){memset(p,0,(n+63)/64*sizeof(unsigned long));}
static bool test_bit(unsigned n,const unsigned long *p){return (p[n/64]>>(n%64))&1;}
static void set_bit(unsigned n,unsigned long *p){p[n/64]|=1UL<<(n%64);}
static __attribute__((unused)) void clear_bit(unsigned n,unsigned long *p){p[n/64]&=~(1UL<<(n%64));}
static void *dma_alloc_coherent(struct device *d,size_t n,dma_addr_t *a,int f){(void)d;(void)f;return allocate(n,true,a);}
static void dma_free_coherent(struct device *d,size_t n,void *p,dma_addr_t a){(void)d;(void)n;(void)a;deallocate(p);}
static bool dev_is_dma_coherent(struct device *d){return d->coherent;}
static void dma_wmb(void){barriers++;}
static void *model_memcpy(void *to,const void *from,size_t n){
 if(n==92)for(unsigned i=0;i<12;i++)if(allocations[i].ptr&&(uintptr_t)to>=(uintptr_t)allocations[i].ptr&&(uintptr_t)to+n<=(uintptr_t)allocations[i].ptr+allocations[i].size){payload_epoch=barriers;payload_target=to;}
 return memcpy(to,from,n);
}
#define memcpy model_memcpy
static u32 model_write_once(u32 *to,u32 value){
 if((value&GENMASK(29,28))==(2U<<28)){
  assert(expected_entry&&payload_target==(u8 *)to+4&&barriers>payload_epoch);
  assert(!memcmp((u8 *)to+4,expected_entry+4,92));
 }
 return *to=value;
}
#define WRITE_ONCE(x,v) model_write_once(&(x),(v))
static unsigned register_offset(const volatile void *address){
 uintptr_t off=(uintptr_t)address-(uintptr_t)fe;assert(off<sizeof(fe)&&!(off&3));return off;
}
static u32 readl(const volatile void *address){
 unsigned off=register_offset(address);
 for(unsigned e=0;e<2;e++){
  unsigned reg=off-profile->ppe_offset[e];
  if(reg==0x200&&force_busy)return fe[off/4]|BIT(31);
  if(reg==0x33c&&!mib_timeout)fe[off/4]&=~BIT(16);
  if(reg>=0x340&&reg<=0x34c){mib_reads++;return counters[e][(reg-0x340)/4];}
 }
 return fe[off/4];
}
static void writel(u32 value,volatile void *address){unsigned off=register_offset(address);fe[off/4]=value;register_writes++;for(unsigned e=0;e<2;e++)if(off==profile->ppe_offset[e]+0x33c)serial_engine=e;}
#define readl_poll_timeout(address,value,condition,delay,timeout) ((value)=readl(address),(condition)?0:-ETIMEDOUT)
static int regmap_update_bits(struct regmap *r,u32 reg,u32 mask,u32 value){
 (void)r;assert(reg==0x34&&mask==BIT(31)&&!(mask&BIT(6)));if(fail_reset)return -EIO;
 if(value){resets++;for(unsigned e=0;e<2;e++)fe[(profile->ppe_offset[e]+0x200)/4]=0;}
 return 0;
}
static void usleep_range(unsigned a,unsigned b){assert(a<=b);}
static int route(void *ctx,bool enable){assert(ctx==fe);if(enable&&fail_route_enable)return -EIO;routed=enable;return 0;}
'''
body=r'''
static void clean_model(const struct mtk_ppe_profile *p){
 assert(!live);profile=p;memset(fe,0,sizeof(fe));memset(counters,0,sizeof(counters));
 alloc_calls=fail_alloc_at=high_dma_kind=barriers=resets=register_writes=mib_reads=0;
 force_busy=fail_reset=fail_route_enable=mib_timeout=routed=false;next_dma=0x1000000;
 expected_entry=NULL;payload_target=NULL;payload_epoch=0;
 fe[p->mdma_offset/4]=0xdecafbad;fe[0x10/4]=0x39abcdef;
}
static struct mtk_ppe_native_host host(struct device *d,struct regmap *r){return (struct mtk_ppe_native_host){d,fe,sizeof(fe),r,profile,fe,route};}
static unsigned cases;
int main(void){
 for(unsigned fmt=0;fmt<2;fmt++){
  const struct mtk_ppe_profile *p=fmt?&mtk_ppe_profile_mt6990:&mtk_ppe_profile_mt6890;
  struct device dev={0};struct regmap map={0};
  for(unsigned fail=1;fail<=6;fail++){
   clean_model(p);struct mtk_ppe_native_hw hw={0};struct mtk_ppe_native_host h=host(&dev,&map);fail_alloc_at=fail;
   assert(mtk_ppe_native_hw_alloc(&hw,&h)==-ENOMEM&&!live&&!register_writes);cases++;
  }
  for(unsigned high=1;high<=2;high++){
   clean_model(p);struct mtk_ppe_native_hw hw={0};struct mtk_ppe_native_host h=host(&dev,&map);high_dma_kind=high;
   assert(mtk_ppe_native_hw_alloc(&hw,&h)==-ERANGE&&!live&&!register_writes);cases++;
  }
  clean_model(p);struct mtk_ppe_native_hw hw={0};struct mtk_ppe_native_host h=host(&dev,&map);
  dev.coherent=true;assert(mtk_ppe_native_hw_alloc(&hw,&h)==-EOPNOTSUPP&&!live);dev.coherent=false;cases++;
  struct mtk_ppe_profile bad=*p;bad.reset_mask|=BIT(6);h.profile=&bad;
  assert(mtk_ppe_native_hw_alloc(&hw,&h)==-EINVAL&&!live);h.profile=p;cases++;
  assert(!mtk_ppe_native_hw_alloc(&hw,&h)&&live==6&&!register_writes);cases++;
  assert(mtk_ppe_native_hw_alloc(&hw,&h)==-EBUSY&&live==6);cases++;
  /* A fresh MED path needs valid CPU-miss delivery before any FT grant. */
  assert(!mtk_ppe_native_hw_prepare_software(&hw)&&hw.enabled&&!routed&&!hw.dma_safe);cases++;
  for(unsigned e=0;e<2;e++){
   assert(fe[(p->ppe_offset[e]+0x220)/4]==hw.bank[e].foe_dma);
   assert(fe[(p->ppe_offset[e]+0x24c)/4]==p->default_cpu_port1);
   assert(((fe[(p->ppe_offset[e]+0x21c)/4]>>4)&3)==2);
   for(unsigned n=0;n<p->entries;n++)assert(!test_bit(n,hw.bank[e].used));
   cases++;
  }
  assert(fe[p->mdma_offset/4]==0xdecafbad&&fe[0x10/4]==0x39abcdef);cases++;
  unsigned prepared_resets=resets;
  assert(!mtk_ppe_native_hw_prepare_software(&hw)&&resets==prepared_resets&&!routed);cases++;
  assert(!mtk_ppe_native_hw_start(&hw)&&hw.enabled&&routed&&!hw.dma_safe&&resets==prepared_resets);cases++;
  unsigned before=resets;assert(!mtk_ppe_native_hw_start(&hw)&&resets==before);cases++;
  for(unsigned e=0;e<2;e++){
   u32 cfg=fe[(p->ppe_offset[e]+0x21c)/4];assert(!(cfg&BIT(3))&&(cfg&7)==4&&((cfg>>4)&3)==2);
   assert(fe[(p->ppe_offset[e]+0x204)/4]==BIT(13));
   assert(fe[(p->ppe_offset[e]+0x220)/4]==hw.bank[e].foe_dma);cases++;
  }
  struct mtk_ppe_ipv4_rule rule={.original={0x0a000001,0x0a000002,1234,443},.translated={0x0a000003,0x0a000002,4321,443},.ingress_port=1,.egress_port=10,.channel=7,.vlan=-1};
  u8 entry[96];u16 index[4];u16 bucket=mtk_ppe_ipv4_hash(&rule.original);
  for(unsigned e=0;e<2;e++){
   struct mtk_ppe_ipv4_rule r=rule;
   for(unsigned n=0;n<4;n++){
    while(mtk_ppe_ipv4_hash(&r.original)!=bucket)r.original.src++;
    assert(!mtk_ppe_ipv4_prepare(p,&r,entry,96));expected_entry=entry;
    assert(!mtk_ppe_native_hw_commit(&hw,e,entry,&index[n])&&index[n]==bucket+n);cases++;
    u16 poisoned=0xbeef;assert(mtk_ppe_native_hw_commit(&hw,e,entry,&poisoned)==-EEXIST&&poisoned==0xbeef);cases++;
    r.original.src++;
   }
   while(mtk_ppe_ipv4_hash(&r.original)!=bucket)r.original.src++;
   assert(!mtk_ppe_ipv4_prepare(p,&r,entry,96));u16 output=0xbeef;
   assert(mtk_ppe_native_hw_commit(&hw,e,entry,&output)==-ENOSPC&&output==0xbeef);cases++;
   mtk_ppe_native_hw_invalidate(&hw,e,index[0]);
   assert(!get_unaligned_le32(hw.bank[e].foe+index[0]*96)&&test_bit(index[0],hw.bank[e].used));
   assert(mtk_ppe_native_hw_commit(&hw,e,entry,&output)==-ENOSPC);cases++;
   for(unsigned i=0;i<4;i++)counters[e][i]=0x12345678U+i*0x23456789U;
   u64 bytes=0,packets=0;unsigned reads=mib_reads;
   assert(!mtk_ppe_native_hw_stats(&hw,e,index[1],&bytes,&packets)&&bytes&&packets&&serial_engine==e);
   assert(mib_reads-reads==(fmt?4:3));cases++;
   assert(mtk_ppe_native_hw_stats(&hw,e,index[0],&bytes,&packets)==-ENOENT&&!bytes&&!packets);cases++;
  }
  assert(!mtk_ppe_native_hw_stop(&hw)&&!hw.enabled&&!routed&&hw.dma_safe);cases++;
  assert(fe[p->mdma_offset/4]==0xdecafbad);assert(!mtk_ppe_native_hw_start(&hw));cases++;
  expected_entry=entry;assert(!mtk_ppe_native_hw_commit(&hw,0,entry,&index[0]));cases++;
  mib_timeout=true;u64 bytes=1,packets=1;
  assert(mtk_ppe_native_hw_stats(&hw,0,index[0],&bytes,&packets)==-ETIMEDOUT&&!bytes&&!packets&&!hw.enabled&&!routed&&hw.faults);cases++;
  assert(mtk_ppe_native_hw_start(&hw)==-EIO);cases++;
  assert(!mtk_ppe_native_hw_free(&hw)&&!live);cases++;
  /* A failed baseline initialization is latched; later notifications cannot
   * retry its reset. No table DMA was published, so ordinary free is safe. */
  clean_model(p);memset(&hw,0,sizeof(hw));h=host(&dev,&map);assert(!mtk_ppe_native_hw_alloc(&hw,&h));
  fail_reset=true;assert(mtk_ppe_native_hw_prepare_software(&hw)==-EIO&&!hw.enabled&&!hw.dma_exposed&&hw.dma_safe&&hw.faults);cases++;
  fail_reset=false;unsigned attempts=resets;assert(mtk_ppe_native_hw_prepare_software(&hw)==-EIO&&resets==attempts);cases++;
  assert(!mtk_ppe_native_hw_free(&hw));cases++;
  /* Stop/reset failure must retain valid bases and allocations until a later
   * independently successful quiesce, never direct an in-flight DMA to zero.
   */
  for(unsigned mode=0;mode<2;mode++){
   clean_model(p);memset(&hw,0,sizeof(hw));h=host(&dev,&map);assert(!mtk_ppe_native_hw_alloc(&hw,&h));assert(!mtk_ppe_native_hw_start(&hw));
   force_busy=mode==0;fail_reset=mode==1;
   assert(mtk_ppe_native_hw_stop(&hw)==-ETIMEDOUT&&!hw.dma_safe&&!routed);cases++;
   assert(fe[(p->ppe_offset[0]+0x220)/4]==hw.bank[0].foe_dma);
   assert(mtk_ppe_native_hw_free(&hw)==-EBUSY&&live==6);cases++;
   force_busy=fail_reset=false;assert(!mtk_ppe_native_hw_stop(&hw)&&hw.dma_safe);cases++;
   assert(!mtk_ppe_native_hw_free(&hw)&&!live);cases++;
  }
  clean_model(p);memset(&hw,0,sizeof(hw));h=host(&dev,&map);assert(!mtk_ppe_native_hw_alloc(&hw,&h));fail_route_enable=true;
  assert(mtk_ppe_native_hw_start(&hw)==-EIO&&!hw.enabled&&!routed&&hw.dma_safe);cases++;
  assert(!mtk_ppe_native_hw_free(&hw)&&!live);cases++;
 }
 printf("PASS: %u actual hardware-backend model scenarios; both profiles, DMA allocation/bounds/unwind, register scope, state-last ordering, four-way collisions, duplicate refusal, quarantine, counters, timeouts and preserved unsafe DMA; no hardware\n",cases);
}
'''
with tempfile.TemporaryDirectory(prefix='sc-ppe-hw-') as temp:
 root=Path(temp);inc=root/'include/linux';inc.mkdir(parents=True)
 for name in required:(inc/name).write_text(headers[name])
 for folder,names in [('mdma',['mtk_ppe_mdma_tx.h','mtk_ppe_mdma_entry.h']),('core',['mtk_ppe_ipv4.h','mtk_ppe_profile.h'])]:
  for name in names:(inc/name).write_bytes((base/folder/name).read_bytes())
 source=prefix+owned('mtk_ppe_native_hw.h')+owned('mtk_ppe_native_hw.c')+body
 flags=['-std=gnu11','-Wall','-Wextra','-Werror','-Wno-misleading-indentation','-fsanitize=address,undefined','-fno-omit-frame-pointer','-g','-I'+str(root/'include')]
 env=dict(os.environ,ASAN_OPTIONS=('detect_leaks=1' if sys.platform.startswith('linux') else 'detect_leaks=0')+':abort_on_error=1',UBSAN_OPTIONS='halt_on_error=1')
 src=root/'test.c';exe=root/'test';src.write_text(source)
 subprocess.run([os.environ.get('CC','cc'),*flags,str(src),'-o',str(exe)],check=True)
 subprocess.run([str(exe)],check=True,env=env,timeout=30)
 controls={'missing-publication-barrier':(' dma_wmb();\n ib1 = mtk_ppe_ipv4_bind_word',' ib1 = mtk_ppe_ipv4_bind_word'),'unsafe-DMA-free':(' if (hw->dma_exposed && !hw->dma_safe)\n  return -EBUSY;',''),'reuse-quarantined-slot':(' ppe_cache(hw, engine, true);\n}\nint mtk_ppe_native_hw_stats',' clear_bit(index, hw->bank[engine].used);\n ppe_cache(hw, engine, true);\n}\nint mtk_ppe_native_hw_stats')}
 for name,(before,after) in controls.items():
  if before not in source:raise ValueError('mutation context differs: '+name)
  src.write_text(source.replace(before,after,1));subprocess.run([os.environ.get('CC','cc'),*flags,str(src),'-o',str(exe)],check=True)
  result=subprocess.run([str(exe)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
  if not result.returncode:raise ValueError('mutation escaped: '+name)
 print('PASS: publication-barrier, unsafe-free and slot-reuse mutations rejected')
