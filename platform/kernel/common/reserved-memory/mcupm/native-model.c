/* SPDX-License-Identifier: GPL-2.0-only */

#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
typedef uint64_t phys_addr_t;
#define CONFIG_OF_RESERVED_MEM 1
#define __init
#define __iomem
#define NUMS_MCUPM_MEM_ID 3
#define MCUPM_MBOX_TOTAL 3
#define MCUPM_MEM_RESERVED_KEY "test-only-reserved-memory"
#define check_add_overflow(a,b,d) __builtin_add_overflow((a),(b),(d))
#define pr_info(...) do {} while(0)
#define pr_debug(...) do {} while(0)
struct device_node {int unused;};
struct reserved_mem {phys_addr_t base,size;};
struct mcupm_reserve_mblock {phys_addr_t start_phys,start_virt,size;};
static struct mcupm_reserve_mblock mcupm_reserve_mblock[3];
static phys_addr_t mcupm_mem_base_phys,mcupm_mem_base_virt,mcupm_mem_size;
static bool has_reserved_memory,skip_logger;
static struct device_node node;
static struct reserved_mem region;
static int present,lookup_ok,refs,map_ok,map_calls,unmap_calls,corrupt_on_map,ipi_calls,plt_calls,time_calls,thread_calls;
static const uintptr_t mapped=0x10000000;
static struct device_node *of_find_compatible_node(void *a,void *b,const char *c){if(!present)return NULL;refs++;return &node;}
static struct reserved_mem *of_reserved_mem_lookup(struct device_node *n){assert(n==&node && refs==1);return lookup_ok?&region:NULL;}
static void of_node_put(struct device_node *n){assert(n==&node && refs==1);refs--;}
static void *ioremap_wc(phys_addr_t base,phys_addr_t size){map_calls++;assert(base && size);if(corrupt_on_map)mcupm_mem_size=1;return map_ok?(void *)mapped:NULL;}
static void iounmap(void *p){assert((uintptr_t)p==mapped);unmap_calls++;}
struct device {struct device_node *of_node;};
struct platform_device {struct device dev;};
static struct platform_device *mcupm_pdev;
static int mcupm_mbox_lock[3];
static void *mcupm_task;
static int of_property_read_bool(struct device_node *n,const char *p){return 0;}
static int mtk_ipi_init(struct platform_device *p){ipi_calls++;return 0;}
static void spin_lock_init(int *p){*p=1;}
static int mcupm_plt_module_init(void){plt_calls++;return 0;}
static int mcupm_timesync_init(void){time_calls++;return 0;}
static int mcupm_thread(void *p){return 0;}
static void *kthread_run(int (*p)(void *),void *v,const char *n){thread_calls++;return (void *)1;}

@@LAYOUT@@
@@FUNCTIONS@@

static void reset(void) {
 memset(mcupm_reserve_mblock,0,sizeof(mcupm_reserve_mblock));
 for(unsigned i=0;i<3;i++)mcupm_reserve_mblock[i].size=(i+1)*10;
 mcupm_mem_base_phys=mcupm_mem_base_virt=mcupm_mem_size=0;has_reserved_memory=skip_logger=false;
 present=lookup_ok=map_ok=1;refs=map_calls=unmap_calls=corrupt_on_map=0;
 ipi_calls=plt_calls=time_calls=thread_calls=0;region=(struct reserved_mem){0x1000,0x1000};
}
static void mapped_blocks(void) {
 unsigned off=0;
 for(unsigned i=0;i<3;i++){assert(mcupm_reserve_mblock[i].start_phys==region.base+off);assert(mcupm_reserve_mblock[i].start_virt==mapped+off);off+=(i+1)*10;}
 assert(has_reserved_memory && !refs && map_calls==1);
}
int main(void) {
 for(unsigned bad=0;bad<5;bad++) {
  reset();
  if(bad==0)region.base=0;if(bad==1)region.size=0;if(bad==2){region.base=UINT64_MAX;region.size=2;}
  if(bad==3)region.size=59;if(bad==4)mcupm_reserve_mblock[0].size=UINT64_MAX;
  assert(mcupm_reserve_mem_of_init(&region)==-EINVAL);assert(!mcupm_mem_base_phys && !mcupm_mem_size);
  assert(mcupm_map_memory_region()==-EINVAL && !map_calls && !refs && !has_reserved_memory);
  assert(mcupm_reserve_memory_init()==-EINVAL && !map_calls && !refs && !has_reserved_memory);
  struct platform_device p={{&node}};assert(mcupm_device_probe(&p)==-EINVAL);assert(!ipi_calls && !thread_calls);
 }
 reset();lookup_ok=0;assert(mcupm_map_memory_region()==-EINVAL && !refs && !map_calls);
 reset();present=0;assert(!mcupm_map_memory_region() && skip_logger && !has_reserved_memory && !map_calls);
 reset();present=0;struct platform_device p={{&node}};assert(!mcupm_device_probe(&p));assert(ipi_calls==1 && plt_calls==1 && time_calls==1 && thread_calls==1);
 reset();map_ok=0;assert(mcupm_map_memory_region()==-ENOMEM && !refs && !has_reserved_memory);
 reset();assert(!mcupm_map_memory_region());mapped_blocks();
 reset();assert(!mcupm_reserve_mem_of_init(&region));for(unsigned i=0;i<3;i++)assert(!mcupm_reserve_mblock[i].start_virt);assert(!mcupm_reserve_memory_init());mapped_blocks();
 reset();corrupt_on_map=1;assert(mcupm_map_memory_region()==-EINVAL && unmap_calls==1 && !mcupm_mem_base_virt && !has_reserved_memory);
 reset();
#ifndef MODULE
 assert(!mcupm_reserve_mem_of_init(&region));
#endif
 assert(!mcupm_device_probe(&p));assert(ipi_calls==1 && plt_calls==1 && time_calls==1 && thread_calls==1);mapped_blocks();
 puts("PASS actual MCUPM module/built-in caller bounds, pre-map refusal, OF references, mapping unwind and mandatory PM probe continuation");
}
