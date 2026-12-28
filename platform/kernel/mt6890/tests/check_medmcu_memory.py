#!/usr/bin/env python3
"""Prove the actual opt-in LK decoder against reserved-region and OF lifetime failures."""
import argparse
from pathlib import Path
import runpy
import subprocess
import tempfile

p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tree',type=Path,required=True);a=p.parse_args()
base=a.tree/'drivers/misc/mediatek/medmcu/rv33'
header=(base/'mt6890-medmcu-lk-memory.h').read_text();helper=(base/'medmcu_helper.c').read_text()
function=runpy.run_path(str(Path(__file__).parent/'source_tools.py'))['function']
assert 'IS_ENABLED(CONFIG_MTK_MEDMCU_LK_RESERVED)' in helper
assert 'IS_ENABLED(CONFIG_MTK_MEDMCU_V1_SHORT_RESOURCES)' in helper
assert '#ifndef MED_V2' in helper
code=r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
typedef uint8_t u8;typedef uint64_t phys_addr_t;
#define __init
#define PAGE_SIZE 4096
struct reserved_mem{phys_addr_t base,size;};
struct device_node{int refs;struct reserved_mem *region;};
static struct device_node med,parent,child[2];static struct reserved_mem regions[2];
static u8 storage[20];static u8 *wire=storage+1;static int length=16;
static bool med_present=true,parent_present=true,property_present=true;
static uint64_t get_unaligned_le64(const void *p){const u8*b=p;uint64_t v=0;for(int n=7;n>=0;n--)v=v<<8|b[n];return v;}
static uint32_t get_unaligned_le32(const void *p){const u8*b=p;uint32_t v=0;for(int n=3;n>=0;n--)v=v<<8|b[n];return v;}
static struct device_node *of_find_compatible_node(void *a,void*b,const char *s){assert(!a&&!b&&!strcmp(s,"mediatek,medmcu"));if(!med_present)return 0;med.refs++;return &med;}
static void *of_get_property(struct device_node*n,const char*s,int*l){assert(n==&med&&!strcmp(s,"reserve_memory_medmcu_desc"));*l=length;return property_present?wire:0;}
static struct device_node *of_find_node_by_path(const char*s){assert(!strcmp(s,"/reserved-memory"));if(!parent_present)return 0;parent.refs++;return &parent;}
static void of_node_put(struct device_node*n){if(n){assert(n->refs>0);n->refs--;}}
static struct device_node *first_child(void){child[0].refs++;return &child[0];}
static struct device_node *next_child(struct device_node*n){of_node_put(n);if(n==&child[1])return 0;child[1].refs++;return &child[1];}
#define for_each_child_of_node(p,c) for((c)=first_child();(c);(c)=next_child(c))
static struct reserved_mem *of_reserved_mem_lookup(struct device_node*n){return n->region;}
static void encode(uint64_t b,uint32_t size){for(unsigned n=0;n<8;n++)wire[n]=(u8)(b>>(8*n));for(unsigned n=0;n<4;n++)wire[8+n]=(u8)(size>>(8*n));}
static void reset(void){med_present=parent_present=property_present=true;length=16;regions[0]=(struct reserved_mem){0x60000000,0x40000};regions[1]=(struct reserved_mem){0x50000000,0x330000};child[0].region=&regions[0];child[1].region=&regions[1];encode(0x50000000,0x330000);}
'''
code+=function(header,'mt6890_medmcu_decode_region')+function(header.replace('__init ', ''),'mt6890_medmcu_lk_memory')
code+=r'''
int main(void){
 for(int scenario=0;scenario<13;scenario++){
  reset();phys_addr_t base=0,size=0;
  switch(scenario){
   case 1:med_present=false;break;case 2:parent_present=false;break;case 3:property_present=false;break;
   case 4:length=12;break;case 5:regions[1].base+=0x1000;break;case 6:regions[1].size-=0x1000;break;
   case 7:encode(0,0x330000);break;case 8:encode(0x50000000,0);break;case 9:encode(0x50000001,0x330000);break;
   case 10:encode(UINT64_MAX-4095,0x330000);break;case 11:regions[1].base=0x90000000;encode(0x90000000,0x330000);break;case 12:child[1].region=0;break;
  }
  int ret=mt6890_medmcu_lk_memory(&base,&size);
  if(!scenario){assert(!ret && base==0x50000000 && size==0x330000);}else assert(ret<0 && !base && !size);
  assert(!med.refs&&!parent.refs&&!child[0].refs&&!child[1].refs);
 }
 reset();
 for(int len=0;len<33;len++)if(len!=16){phys_addr_t b=0,n=0;assert(mt6890_medmcu_decode_region(wire,len,0x50000000,0x330000,&b,&n)==-EINVAL);assert(!b&&!n);}
 for(unsigned bit=0;bit<12;bit++){phys_addr_t b=0,n=0;uint64_t value=0x50000000|(1U<<bit);encode(value,0x330000);assert(mt6890_medmcu_decode_region(wire,16,value,0x330000,&b,&n)==-EINVAL);}
 uint64_t addresses[]={0x40000000,0x8ffff000,0x3ffff000,0x90000000};
 for(unsigned i=0;i<4;i++){phys_addr_t b=0,n=0;encode(addresses[i],4096);int ret=mt6890_medmcu_decode_region(wire,16,addresses[i],4096,&b,&n);assert((ret==0)==(i<2));}
 phys_addr_t b=0,n=0;assert(mt6890_medmcu_decode_region(0,16,0,0,&b,&n)==-EINVAL);return 0;
}
'''
with tempfile.TemporaryDirectory() as t:
    source=Path(t)/'med-memory.c';source.write_text(code);exe=Path(t)/'med-memory'
    subprocess.run(['cc','-std=c11','-Wall','-Werror','-fsanitize=address,undefined','-fno-sanitize-recover=all',str(source),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
print('PASS: actual common LK reader: 13 OF/lifetime scenarios, 32 bad lengths, 12 alignments, aperture boundaries, NULL/overflow/mismatch refusal; no mapping or hardware operations; ASan/UBSan')
