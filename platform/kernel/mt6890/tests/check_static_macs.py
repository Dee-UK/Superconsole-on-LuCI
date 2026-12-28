#!/usr/bin/env python3
"""Execute the real native topology callbacks with OF reference accounting."""
import argparse
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

base = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
group = parser.add_mutually_exclusive_group(required=True)
group.add_argument('--tree', type=Path)
group.add_argument('--owned', action='store_true', help='Execute exact owned helper definitions; native source materialization is qualified separately')
parser.add_argument('--no-sanitize', action='store_true', help='Native Alpine environment lacks sanitizer libraries; separate Debian gate remains mandatory')
args = parser.parse_args()
function = runpy.run_path(str(base / 'tests/source_tools.py'))['function']
if args.tree:
    source = (args.tree / 'drivers/misc/mediatek/ethernet/mtk_eth_soc.c').read_text()
    probe = function(source, 'mtk_probe')
    native = probe.index('err = mtk_add_dt_macs(')
    legacy = probe.index('err = auto_detect_device(')
    assert native < legacy and '} else {' in probe[native:legacy]
    assert 'e5_add_stock_fixed_link_macs' not in source
else:
    source = runpy.run_path(str(base / 'recipe/reconcile-static-macs.py'))['NATIVE']
code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
#define MTK_MAC_COUNT 2
#define PHY_MAX_ADDR 32
#define BIT(i) (1U << (i))
#define GENMASK(h,l) (((1U << ((h)+1))-1) & ~((1U << (l))-1))
struct device_node { int refs; bool enabled,mac,fixed; u32 reg;
 int reg_error; struct device_node *next,*child,*phy; };
struct mtk_eth {void *dev;};
static unsigned calls,sequence[2]; static int fail_at=-1;
static void of_node_put(struct device_node *p) {if(p) {assert(p->refs>0);p->refs--;}}
static struct device_node *get(struct device_node *p) {if(p)p->refs++;return p;}
static struct device_node *of_get_next_available_child(struct device_node *p,struct device_node *n) {
 struct device_node *next=n?n->next:p->child;of_node_put(n);
 while(next&&!next->enabled)next=next->next;return get(next);
}
#define for_each_available_child_of_node(p,n) for(n=of_get_next_available_child(p,NULL);n;n=of_get_next_available_child(p,n))
static bool of_device_is_compatible(struct device_node *p,const char *s) {assert(!strcmp(s,"mediatek,eth-mac"));return p->mac;}
static int of_property_read_u32(struct device_node *p,const char *s,u32 *v) {assert(!strcmp(s,"reg"));if(p->reg_error)return p->reg_error;*v=p->reg;return 0;}
static bool of_phy_is_fixed_link(struct device_node *p) {return p->fixed;}
static struct device_node *of_parse_phandle(struct device_node *p,const char *s,int i) {assert(!strcmp(s,"phy-handle")&&!i);return get(p->phy);}
static bool of_device_is_available(struct device_node *p) {return p->enabled;}
#define dev_err_probe(dev,err,...) (err)
static int mtk_add_mac(struct mtk_eth *eth,struct device_node *p) {
 (void)eth;assert(calls<2);sequence[calls]=p->reg;return (int)calls++==fail_at?-517:0;
}
'''
code += function(source, 'mtk_validate_dt_macs') + '\n'
code += function(source, 'mtk_add_dt_macs') + '\n'
code += r'''
static unsigned cases;
static void check(struct device_node *root,struct device_node *nodes,int result,unsigned count) {
 struct mtk_eth eth={0};calls=0;assert(mtk_add_dt_macs(&eth,root)==result);assert(calls==count);
 for(unsigned i=0;i<6;i++)assert(nodes[i].refs==0);
 for(unsigned i=0;i<count;i++)assert(sequence[i]==i);cases++;
}
int main(void) {
 for(int reverse=0;reverse<2;reverse++)for(int fixed0=0;fixed0<2;fixed0++)
 for(int fixed1=0;fixed1<2;fixed1++)for(unsigned address=0;address<32;address++) {
  struct device_node n[6]={0};struct device_node root={0};
  n[0]=(struct device_node){.enabled=true,.mac=true,.fixed=fixed0,.reg=0,.phy=&n[2]};
  n[1]=(struct device_node){.enabled=true,.mac=true,.fixed=fixed1,.reg=1,.phy=&n[3]};
  n[2]=(struct device_node){.enabled=true,.reg=address};n[3]=n[2];
  root.child=&n[reverse];n[reverse].next=&n[!reverse];
  fail_at=-1;check(&root,n,0,2);
  fail_at=0;check(&root,n,-517,1);fail_at=1;check(&root,n,-517,2);fail_at=-1;
  n[1].reg=0;check(&root,n,-EINVAL,0);n[1].reg=2;check(&root,n,-EINVAL,0);n[1].reg=1;
  n[0].reg_error=-EIO;check(&root,n,-EINVAL,0);n[0].reg_error=0;
  n[0].enabled=false;check(&root,n,-ENODEV,0);n[0].enabled=true;
  n[4]=(struct device_node){.enabled=true,.mac=true,.fixed=true,.reg=0};n[!reverse].next=&n[4];
  check(&root,n,-EINVAL,0);n[4].mac=false;check(&root,n,0,2);n[!reverse].next=NULL;
  n[0].fixed=false;n[0].phy=NULL;check(&root,n,-ENODEV,0);n[0].phy=&n[2];
  n[2].enabled=false;check(&root,n,-EINVAL,0);n[2].enabled=true;
  n[2].reg=32;check(&root,n,-EINVAL,0);n[2].reg=0xffffffff;check(&root,n,-EINVAL,0);
  n[2].reg=address;n[2].reg_error=-EIO;check(&root,n,-EINVAL,0);
 }
 printf("PASS: %u actual topology cases; fixed/direct PHY, all MDIO addresses, creation order, malformed/duplicate/missing declarations, defer and OF reference balance; no hardware\n",cases);
 return 0;
}
'''
with tempfile.TemporaryDirectory(prefix='sc-native-macs-') as temporary:
    path = Path(temporary)
    src, exe = path / 'topology.c', path / 'topology'
    src.write_text(code)
    flags = ['-std=c11', '-Wall', '-Wextra', '-Werror', '-Wno-misleading-indentation',
             '-fno-omit-frame-pointer', '-g']
    if not args.no_sanitize:
        flags.append('-fsanitize=address,undefined')
    subprocess.run([os.environ.get('CC', 'cc'), *flags, str(src), '-o', str(exe)], check=True)
    env = dict(os.environ, ASAN_OPTIONS='detect_leaks=' + ('1' if sys.platform.startswith('linux') else '0') + ':abort_on_error=1', UBSAN_OPTIONS='halt_on_error=1')
    subprocess.run([str(exe)], check=True, env=env)
    # A hidden fixed PHY address is incompatible with the declarative contract.
    changed = code.replace('address >= PHY_MAX_ADDR', 'address != 1')
    assert changed != code
    src.write_text(changed)
    subprocess.run([os.environ.get('CC', 'cc'), *flags, str(src), '-o', str(exe)], check=True)
    result = subprocess.run([str(exe)], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert result.returncode != 0
    print('PASS: hardcoded PHY-address regression control rejected')
