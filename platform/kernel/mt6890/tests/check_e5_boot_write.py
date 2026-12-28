#!/usr/bin/env python3
"""Run the real E5 NAND guards over every block: at the MTD entry, the core and both engines."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'tools')]
from source_tools import function
import e5_boot_write as B

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--tree', type=Path, required=True)
p.add_argument('--transformed', action='store_true', help='the tree already has the change')
a = p.parse_args()
src = {n: (a.tree / n).read_bytes() for n in B.FILES}
if not a.transformed:
    src = {n: B.transform(n, d) for n, d in src.items()}
src = {Path(n).name: d.decode() for n, d in src.items()}
core, mtd = src['core_io.c'], src['e5-nand-ubi-mtd.inc']

CODE = r'''
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifndef EUCLEAN
#define EUCLEAN 117
#endif
typedef uint8_t u8; typedef uint32_t u32; typedef uint64_t u64; typedef int64_t loff_t64;
#define loff_t loff_t64
#define __user
#define NANDX_PERFORMANCE_TRACE 0
typedef int atomic_t;
#define ATOMIC_INIT(v) (v)
#define atomic_read(p) (*(p))
static int atomic_cmpxchg(atomic_t *p,int o,int n){int v=*p;if(v==o)*p=n;return v;}
static atomic_t e5_ubi_a_armed;
int nandx_e5_ubi_a_arm(void);
int nandx_e5_ubi_a_arm(void){return atomic_cmpxchg(&e5_ubi_a_armed,0,1)?-EALREADY:0;}
static bool nandx_ab0_session(void){return false;}
static bool nandx_ab0_allows(u64 o,size_t n,bool e,const u8*d,const u8*b){return false;}
enum nandx_op_mode{NANDX_IDLE,NANDX_READ,NANDX_WRITE,NANDX_ERASE};
#define div_up(v,a) (((v)+(a)-1)/(a))
#define div_down(v,a) ((v)/(a))
static bool is_page_align(u64 v){return v%4096==0;}
static bool is_block_align(u64 v){return v%262144==0;}
static bool is_upper_oob_align(u64 v){return v%64==0;}
struct nfi{int sector_spare_size;};
struct nfi_base{struct nfi nfi;bool ecc_en,bad_mark_swap_en,randomize_en;};
struct nand_base{struct nfi*nfi;};
struct nand_ops{u32 row,col,len;u8*data,*oob;int status;};
struct nand_chip{void*nand;u32 page_size,sector_size,sector_spare_size,oob_size,block_size,block_pages;
 int(*write_page)(struct nand_chip*,struct nand_ops*,int);int(*erase_block)(struct nand_chip*,struct nand_ops*,int);};
struct nandx_desc{struct nand_chip*chip;bool ecc_en,multi_en;int min_write_pages,ops_len,ops_current,mode;
 struct{u64 total_size;int ecc_strength;}info;};
static int hits;
static int hit(struct nand_chip*c,struct nand_ops*o,int n){hits++;return 0;}
static struct nfi_base nfi_state={{32},true,true,false};static struct nand_base nand={&nfi_state.nfi};
static struct nand_chip chip={&nand,4096,512,32,64,262144,64,hit,hit};
static struct nandx_desc state={&chip,true,false,1,8192,0,0,{0x40000000,12}},*g_nandx=&state;
#define nfi_to_base(n) (&nfi_state)
#define mem_alloc(n,s) malloc((n)*(s))
#define mem_free(p) free(p)
static void*memchr_inv(const void*v,int c,size_t n){const u8*b=v;for(size_t i=0;i<n;i++)if(b[i]!=(u8)c)return(void*)(b+i);return NULL;}
static int e5_safe_erased_row(struct nand_chip*c,u32 r,u8*raw){return 0;}
#define E5_SAFE_FIRST_ROW (0x13600000ULL/4096)
#define E5_SAFE_END_ROW (0x17600000ULL/4096)
@ENGINES@
static int write_pages(u8*d,u8*o,u64 a,size_t n){struct nand_ops x={a/4096,0,4096,d,o,0};return e5_safe_write_pages(&chip,&x,1);}
static int operation_multi(enum nandx_op_mode m,u8*d,u8*o,u64 a,size_t n){abort();}
static int operation_sequent(enum nandx_op_mode m,u8*d,u8*o,u64 a,size_t n){struct nand_ops x={a/262144*64,0,262144,0,0,0};return e5_safe_erase_blocks(&chip,&x,1);}
@CORE@
/* MTD boundary */
#define MTD_WRITEABLE 0x400
#define MTD_OPS_RAW 2
#define MTD_FAIL_ADDR_UNKNOWN -1LL
#define CAP_SYS_RAWIO 17
static int cap=1;static int capable(int c){return cap;}
static int copy_from_user(void*d,const void*s,size_t n){memcpy(d,s,n);return 0;}
struct lockm{int x;};struct nandx_nfc{struct lockm lock;int info;};struct device{void*parent;};
struct mtd_info{void*priv;struct device dev;u32 flags;u64 size;u32 writesize,erasesize;u64 base;struct{u32 flags;}part;};
struct mtd_oob_ops{int mode;size_t len,retlen,ooblen,oobretlen;u8*datbuf,*oobbuf;};
struct erase_info{u64 addr,len,fail_addr;};
static int pm_runtime_resume_and_get(void*p){return 0;}
static void mutex_lock(struct lockm*l){} static void nandx_release_device(struct mtd_info*m){}
static int bbt_is_bad(int*i,u64 o){return 0;}
static struct mtd_info parts[]={{.size=0x02000000,.writesize=4096,.erasesize=262144,.base=0x11500000},
 {.size=0x04000000,.writesize=4096,.erasesize=262144,.base=0x13600000}};
static struct mtd_info*get_mtd_device_nm(const char*n){return !strcmp(n,"boot_a")?&parts[0]:!strcmp(n,"rootfs_a")?&parts[1]:NULL;}
#define IS_ERR(p) (!(p))
#define PTR_ERR(p) (-ENODEV)
#define put_mtd_device(p) ((void)0)
#define mtd_get_master_ofs(m,o) ((m)->base+(o))
#define WRITE_ONCE(a,b) ((a)=(b))
struct file{int x;};
@MTD@
#define CHECK(v) do{checks++;if(!(v)){fprintf(stderr,"line %d: %s off=%llx arm=%d\n",__LINE__,#v,(unsigned long long)off,arm);return 1;}}while(0)
static int boot(const char*s){loff_t pos=0;return e5_boot_arm_write(NULL,s,strlen(s),&pos);}
static int root(const char*s){loff_t pos=0;return e5_ubi_arm_write(NULL,s,strlen(s),&pos);}
int main(void){
 static u8 page[4096],oob[64];int checks=0,arm=0;u64 off=0;
 struct nandx_nfc nfc={{0},0};struct mtd_info master={.priv=&nfc};
 for(arm=0;arm<4;arm++){
  int a=0,e=0;
  if(arm==1){
   parts[0].base=0x11400000;CHECK(boot("RUN-E5-BOOT-A\n")==-EROFS&&!e5_boot_a_armed);parts[0].base=0x11500000;
   parts[0].size=1;CHECK(boot("RUN-E5-BOOT-A\n")==-EROFS&&!e5_boot_a_armed);parts[0].size=0x02000000;
   CHECK(boot("RUN-E5-UBI-A\n")==-EINVAL&&boot("RUN-E5-BOOT-B\n")==-EINVAL&&boot("")==-EINVAL);
   cap=0;CHECK(boot("RUN-E5-BOOT-A\n")==-EPERM&&!e5_boot_a_armed);cap=1;
   CHECK(boot("RUN-E5-BOOT-A\n")==14&&e5_boot_a_armed&&!e5_ubi_a_armed);
   CHECK((parts[0].flags&MTD_WRITEABLE)&&!(parts[1].flags&MTD_WRITEABLE));
   CHECK(boot("RUN-E5-BOOT-A\n")==-EALREADY);}
  if(arm==2){e5_boot_a_armed=0;CHECK(root("RUN-E5-UBI-A\n")==13&&e5_ubi_a_armed&&!e5_boot_a_armed);}
  if(arm==3)e5_boot_a_armed=1;
  for(off=0;off<state.info.total_size;off+=262144){
   bool in_boot=off>=0x11500000&&off<0x13500000,in_root=off>=0x13600000&&off<0x17600000;
   bool may=(in_boot&&(arm&1))||(in_root&&(arm&2));
   int want=may?0:in_boot||in_root?-EPERM:-EROFS;
   struct mtd_oob_ops o={.len=4096,.datbuf=page};struct erase_info i={.addr=off,.len=262144};
   struct nand_ops w={off/4096,0,4096,page,oob,0},x={off/4096,0,262144,0,0,0};
   hits=0;CHECK(nandx_write(page,oob,off,4096)==want&&hits==may);
   hits=0;CHECK(nandx_erase(off,262144)==want&&hits==may);
   hits=0;CHECK(!e5_safe_write_pages(&chip,&w,1)==may&&hits==may);
   hits=0;CHECK(!e5_safe_erase_blocks(&chip,&x,1)==may&&hits==may);
   hits=0;CHECK(e5_ubi_write_oob(&master,off,&o)==want||may);
   hits=0;CHECK(e5_ubi_erase(&master,&i)==want&&hits==may);
   a+=may;e++;
  }
  CHECK(a==((arm&1)?128:0)+((arm&2)?256:0)&&e==4096);
 }
 off=0x13500000-262144;
 CHECK(nandx_erase(off,524288)==-EROFS&&nandx_write(page,oob,0x13500000-1,2)==-EROFS);
 CHECK(nandx_erase(0x11500000-262144,524288)==-EROFS&&nandx_erase(0x13400000,0x400000)==-EROFS);
 CHECK(nandx_write(page,oob,UINT64_MAX,4096)==-EROFS&&nandx_write(page,oob,0x11500000,UINT64_MAX/2)==-EROFS);
 printf("E5 boot_a window: %d checks PASS\n",checks);return 0;}
'''
window = core[core.index('/* boot_a, for a network'):core.index('#include "lk-ab0-scope.h"')]
engines = (function(src['e5-nand-safe-core.inc'], 'e5_safe_write_pages') + '\n'
           + function(src['e5-nand-ubi-erase.inc'], 'e5_safe_erase_blocks'))
guards = '\n'.join(function(core, n) for n in ('nandx_write', 'nandx_erase'))
entry = mtd[mtd.index('static bool e5_ubi_a_span'):mtd.index('static int e5_ubi_mark_bad')]
entry += '\n'.join(function(mtd, n) for n in ('e5_arm', 'e5_ubi_arm_write', 'e5_boot_arm_write'))
code = (CODE.replace('@ENGINES@', window + engines).replace('@CORE@', guards).replace('@MTD@', entry))


def run(text, name):
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / 'm.c').write_text(text)
        san = [] if os.environ.get('SC_NO_SANITIZE') else ['-fsanitize=address,undefined']
        subprocess.run(['cc', '-std=gnu11', '-O1', '-w', *san, f'{t}/m.c', '-o', f'{t}/m'], check=True)
        return subprocess.run([f'{t}/m'], capture_output=True, text=True)


r = run(code, 'real')
if r.returncode:
    sys.exit(r.stdout + r.stderr)
# The check must notice a window that is too wide, or an arm that opens both partitions.
for old, new in (('0x13500000ULL', '0x13540000ULL'), ('0x11500000ULL && offset', '0x114c0000ULL && offset'),
                 ('atomic_read(&e5_boot_a_armed) ? 0', 'atomic_read(&e5_ubi_a_armed) ? 0')):
    if old not in code or not run(code.replace(old, new), 'mutation').returncode:
        sys.exit('mutation not detected: ' + old)
print(r.stdout.strip() + '; 3 broken variants rejected')
