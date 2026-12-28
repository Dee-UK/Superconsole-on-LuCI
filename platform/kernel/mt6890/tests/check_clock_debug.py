#!/usr/bin/env python3
"""Execute the actual diagnostic lookup and snapshot code with host stubs."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tree',type=Path,required=True);a=p.parse_args()
s=(a.tree/'drivers/clk/mediatek/clkdbg.c').read_text()
def function(name):
    return re.search(r'^static [^\n]+\b'+name+r'\([^;]*?\)\n\{.*?^\}',s,re.M|re.S)[0]
source=r'''
#include <assert.h>
#include <string.h>
#include <stdint.h>
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
typedef uint32_t u32;
#define STA_NUM 2
struct clk { int id; };
struct seq_file { int unused; };
struct provider_clk { struct clk *ck; const char *ck_name; };
static struct clk good={7};
static struct provider_clk clocks[]={{&good,"present"},{NULL,NULL}};
static int lookups, operations;
static struct provider_clk *get_all_provider_clks(void) { lookups++;return clocks; }
static u32 live_values[]={11,23};
static int live_present=1;
static u32 *read_spm_pwr_status(void) { return live_present?live_values:NULL; }
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
#define IS_ERR_OR_NULL(p) (!(p)||IS_ERR(p))
#define PTR_ERR(p) ((long)(p))
static void seq_printf(struct seq_file *s,const char *fmt,...) { (void)s;(void)fmt; }
static int operate(struct clk *clk) { assert(clk==&good);operations++;return 9; }
'''
source+='\n'.join(function(n) for n in ('__clk_dbg_lookup_pvdck','__clk_dbg_lookup','save_pwr_status','clkop_int_ckname'))
source+=r'''
int main(void) {
 assert(__clk_dbg_lookup(NULL)==NULL);assert(lookups==0);
 assert(__clk_dbg_lookup("missing")==NULL);
 assert(__clk_dbg_lookup("present")==&good);
 struct seq_file seq={0};
 assert(clkop_int_ckname(operate,"op",NULL,NULL,&seq)==-ENOENT);
 assert(clkop_int_ckname(operate,"op","missing",NULL,&seq)==-ENOENT);
 assert(operations==0);
 assert(clkop_int_ckname(operate,"op",NULL,&good,&seq)==9);assert(operations==1);
 u32 snapshot[]={1,2};save_pwr_status(snapshot);assert(snapshot[0]==11&&snapshot[1]==23);
 live_present=0;snapshot[0]=29;save_pwr_status(snapshot);assert(snapshot[0]==29);
 return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    f=Path(tmp)/'clock.c';f.write_text(source);exe=Path(tmp)/'clock'
    # Vendor function retains unused public argument; do not alter its signature.
    subprocess.run(['cc','-std=c11','-Wall','-Werror',str(f),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
print('PASS: NULL/missing/present clock, no invalid operation, snapshot copy and unavailable source')
