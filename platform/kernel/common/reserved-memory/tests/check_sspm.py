#!/usr/bin/env python3
"""Compile the actual owned SSPM routines against OF/MMIO failure models."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
BASE = Path(__file__).resolve().parents[1]
MODEL = r'''
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <errno.h>
typedef uint64_t phys_addr_t;
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint32_t __be32;
#define __iomem
#define __init
#define check_add_overflow(a,b,p) __builtin_add_overflow(a,b,p)
#define dev_err(...) ((void)0)
#define dev_info(...) ((void)0)
#define pr_info(...) ((void)0)
#define pr_debug(...) ((void)0)
#define pr_err(...) ((void)0)
#define SSPM_MEM_RESERVED_KEY "mediatek,reserve-memory-sspm_share"
struct device_node { int n; bool available; int refs; bool share; };
struct device {struct device_node *of_node;};
struct platform_device {struct device dev;};
struct reserved_mem {phys_addr_t base,size;};
static struct device_node nodes[3], consumer;
static struct reserved_mem regions[3];
static struct platform_device pdev;
static struct platform_device *sspm_pdev = &pdev;
static phys_addr_t sspm_mem_base_phys,sspm_mem_base_virt,sspm_mem_size;
static int native,base_present,size_present,base_len,size_len,base_error,size_error;
static u32 base_value,size_value;
static int lookup_fail,map_fail,map_calls,read_calls,cases;
static struct device_node *of_node_get(struct device_node *n){if(n)n->refs++;return n;}
static void of_node_put(struct device_node *n){if(n){n->refs--;assert(n->refs>=0);}}
static struct device_node *next_node(struct device_node *n){int i=n?n->n+1:0;of_node_put(n);return i<3?of_node_get(&nodes[i]):NULL;}
#define for_each_compatible_node(n,t,c) for(n=next_node(NULL);n;n=next_node(n))
static bool of_device_is_available(struct device_node *n){return n->available;}
static bool of_device_is_compatible(struct device_node *n,const char *s){(void)s;return n->share;}
static void *of_find_property(struct device_node *n,const char *s,void *l){(void)n;(void)l;int p=!strcmp(s,"memory-region")?native:!strcmp(s,"sspm_res_ram_start")?base_present:size_present;return p?(void*)1:NULL;}
static const void *of_get_property(struct device_node *n,const char *s,int *l){(void)n;if(!strcmp(s,"memory-region")){*l=native;return &native;}*l=!strcmp(s,"sspm_res_ram_start")?base_len:size_len;return &native;}
static struct device_node *of_parse_phandle(struct device_node *n,const char *s,int i){(void)n;(void)s;(void)i;return native==4?of_node_get(&nodes[0]):NULL;}
static struct reserved_mem *of_reserved_mem_lookup(struct device_node *n){return lookup_fail?NULL:&regions[n->n];}
static int of_property_read_u32(struct device_node *n,const char *s,u32 *v){(void)n;read_calls++;bool b=!strcmp(s,"sspm_res_ram_start");if(b?base_error:size_error)return -EINVAL;*v=b?base_value:size_value;return 0;}
static void *ioremap_wc(phys_addr_t b,phys_addr_t z){assert(b&&z);map_calls++;return map_fail?NULL:(void *)(uintptr_t)0x10000000;}
'''
HELPER_MODEL = r'''
typedef int atomic_t;
static atomic_t sspm_inited;
static unsigned int sspm_ready;
static void *sspm_workqueue;
static int service_fail, service_calls, workqueue_fail, mpu_calls;
static int atomic_cmpxchg(atomic_t *a,int o,int v){int p=*a;if(p==o)*a=v;return p;}
static void atomic_set(atomic_t *a,int v){*a=v;}
static void *create_workqueue(const char *n){(void)n;return workqueue_fail?NULL:(void*)1;}
static int sspm_sysfs_init(void){service_calls++;return service_fail==1?-EIO:0;}
static int sspm_plt_init(void){service_calls++;return service_fail==2?-EIO:0;}
static int sspm_timesync_init(void){service_calls++;return service_fail==3?-EIO:0;}
void sspm_lock_emi_mpu(void){mpu_calls++;}
#define CONFIG_OF_RESERVED_MEM 1
#define SSPM_PLT_SERV_SUPPORT 1
#define SSPM_TIMESYNC_SUPPORT 1
'''
MAIN = r'''
static void reset(void){
 for(int i=0;i<3;i++){assert(!nodes[i].refs);nodes[i]=(struct device_node){i,i==0,0,true};regions[i]=(struct reserved_mem){0x7edf0000,0x210000};}
 pdev.dev.of_node=&consumer;native=base_present=size_present=base_error=size_error=lookup_fail=map_fail=map_calls=read_calls=0;
 base_len=size_len=4;base_value=0x7edf0000;size_value=0x210000;
 sspm_mem_base_phys=sspm_mem_base_virt=sspm_mem_size=0;
 for(int i=0;i<NUMS_MEM_ID;i++)sspm_reserve_mblock[i].start_phys=sspm_reserve_mblock[i].start_virt=0;
 sspm_inited=sspm_ready=service_fail=service_calls=workqueue_fail=mpu_calls=0;sspm_workqueue=NULL;
}
static void result(int expected){int r=sspm_reserve_memory_init();assert(r==expected);for(int i=0;i<3;i++)assert(!nodes[i].refs);if(r){assert(!map_calls||map_fail);assert(!sspm_mem_base_phys);for(int i=0;i<NUMS_MEM_ID;i++)assert(!sspm_reserve_mblock[i].start_phys);}cases++;}
int main(void){
 /* Model a failed getter preserving stack contents. These are deliberately
  * seeded controls, not a claim about the precise origin of UART stack values. */
 reset();u32 b=0x2c5,z=0;base_error=size_error=1;
 (void)of_property_read_u32(&consumer,"sspm_res_ram_start",&b);
 (void)of_property_read_u32(&consumer,"sspm_res_ram_size",&z);
 assert(b==0x2c5&&z==0);result(0);assert(map_calls==1&&read_calls==2);assert(sspm_mem_base_phys==0x7edf0000);cases++;
 reset();result(0);assert(!read_calls);uint64_t sum=0;for(int i=0;i<NUMS_MEM_ID;i++){assert(sspm_reserve_mblock[i].start_phys==0x7edf0000+sum);sum+=sspm_reserve_mblock[i].size;}assert(sum==0x10f000);cases++;
 reset();native=4;result(0);
 reset();native=8;result(-EINVAL);
 reset();native=4;nodes[0].available=false;result(-EINVAL);
 reset();native=4;nodes[0].share=false;result(-EINVAL);
 reset();nodes[1].available=true;result(-EINVAL);
 reset();nodes[0].available=false;result(-ENODEV);
 reset();lookup_fail=1;result(-ENODEV);
 reset();regions[0].base=0;result(-EINVAL);
 reset();regions[0].size=0;result(-EINVAL);
 reset();regions[0].base=UINT64_MAX;result(-EINVAL);
 reset();regions[0].base=0x7feb0000;regions[0].size=0x100000;result(-ENOSPC);
 reset();regions[0].size=0x10efff;result(-ENOSPC);
 reset();regions[0].size=0x10f000;result(0);
 reset();map_fail=1;result(-ENOMEM);
 reset();base_present=1;result(-EINVAL);
 reset();size_present=1;result(-EINVAL);
 for(int n=0;n<2;n++)for(int len=0;len<13;len++){if(len==4)continue;reset();base_present=size_present=1;if(n)size_len=len;else base_len=len;result(-EINVAL);}
 reset();base_present=size_present=base_error=1;result(-EINVAL);
 reset();base_present=size_present=size_error=1;result(-EINVAL);
 reset();base_present=size_present=1;base_value=0x2c5;size_value=0;result(-EINVAL);
 reset();base_present=size_present=1;result(0);
 reset();regions[0].base=UINT64_C(0x100000000);result(0);assert(sspm_mem_base_phys==UINT64_C(0x100000000));cases++;
 reset();uint64_t original=sspm_reserve_mblock[0].size;sspm_reserve_mblock[0].size=UINT64_MAX;result(-EOVERFLOW);sspm_reserve_mblock[0].size=original;
 reset();assert(sspm_module_init()==0);assert(sspm_ready&&mpu_calls==1&&service_calls==3);assert(sspm_module_init()==0&&mpu_calls==1);cases++;
 reset();regions[0].size=0;assert(sspm_module_init()==-EINVAL);assert(!sspm_ready&&!service_calls&&!mpu_calls);assert(sspm_module_init()==-EBUSY);cases++;
 reset();workqueue_fail=1;assert(sspm_module_init()==-ENOMEM);assert(!sspm_ready&&!mpu_calls);cases++;
 for(int i=1;i<=3;i++){reset();service_fail=i;assert(sspm_module_init()==-EIO);assert(!sspm_ready&&!mpu_calls);assert(sspm_module_init()==-EBUSY);cases++;}
 printf("SSPM actual routines: %d model scenarios passed; mandatory PM retained; no hardware claim\n",cases);
 return 0;
}
'''


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference',type=Path,required=True,help='pinned original SSPM v2 directory')
    p.add_argument('--no-sanitize',action='store_true')
    a=p.parse_args()
    transform=runpy.run_path(str(BASE/'prepare-sspm.py'))['transform']
    lock=json.loads((BASE/'source.lock.json').read_text())
    transformed={}
    for name,row in lock['files'].items():
        raw=(a.reference/name).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==row['before']
        transformed[name]=transform(name,raw).decode()
        assert hashlib.sha256(transformed[name].encode()).hexdigest()==row['after']
    helper=transformed['sspm_helper.c']
    module=helper[helper.index('static int __init sspm_module_init(void)'):helper.index('static int __init sspm_device_probe(')]
    probe=helper[helper.index('static int __init sspm_device_probe('):helper.index('EXPORT_SYMBOL_GPL(sspm_ipidev);')]
    assert probe.index('ret = sspm_reserve_memory_init();') < probe.index('mtk_mbox_probe(')
    assert 'ret = sspm_module_init();\n\tif (ret)\n\t\treturn ret;' in probe
    layout='#define _SSPM_INTERNAL_\n#define CONFIG_MTK_MET_MEM_ALLOC 1\n'
    for name in ('sspm_reservedmem.h','sspm_reservedmem_define.h'):
        raw=(a.reference/name).read_bytes()
        expected={'sspm_reservedmem.h':'0ed5dc4c7ffd2edd1634ac4baabf2ab8061bcd84f5bda178338429d277628cb8','sspm_reservedmem_define.h':'04c0c59d0ea99efcf777e6307323929493507b81d77226a76acb3235951afc97'}[name]
        assert hashlib.sha256(raw).hexdigest()==expected
        layout+='\n'.join(line for line in raw.decode().splitlines() if not line.startswith('#include'))+'\n'
    source=MODEL+layout+(BASE/'sspm-memory.inc').read_text()+(BASE/'sspm-init.inc').read_text()+HELPER_MODEL+module+MAIN
    flags=['-std=gnu11','-O1','-g','-Wall','-Wextra','-Werror','-Wno-sign-compare']
    if not a.no_sanitize:flags+=['-fsanitize=address,undefined','-fno-omit-frame-pointer']
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);c=root/'model.c';exe=root/'model';c.write_text(source)
        subprocess.run([os.environ.get('CC','cc'),*flags,str(c),'-o',str(exe)],check=True)
        subprocess.run([str(exe)],check=True)
        # Removing bounds validation must make the negative control fail.
        mutant=source.replace('if (total > size) {','if (false) {')
        c.write_text(mutant)
        subprocess.run([os.environ.get('CC','cc'),*flags,str(c),'-o',str(exe)],check=True)
        r=subprocess.run([str(exe)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        assert r.returncode!=0,'undersized mapping mutation survived'
    print('Source guards, failed-getter control, probe propagation and undersize mutation: PASS')


if __name__=='__main__':main()
