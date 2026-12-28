#!/usr/bin/env python3
"""Run the actual native DT/NVMEM resolution callback with controlled providers."""
import argparse
from pathlib import Path
import runpy
import subprocess
import tempfile
h = runpy.run_path(str(Path(__file__).with_name('source_tools.py')))
p = argparse.ArgumentParser(description=__doc__); p.add_argument('--tree', type=Path, required=True); a = p.parse_args()
s = (a.tree/'drivers/misc/mediatek/ethernet/mtk_eth_soc.c').read_text()
assert s.index('err = mtk_resolve_mac_identity(np, identity);') < s.index('eth->netdev[id] = alloc_etherdev(')
assert 'hex_dump(' not in s and 'load MAC address %pM' not in s
assert 'if (err)\n\t\t\tgoto err_free_dev;' in s
builder=h['function'](s,'build_mac_interface')
assert 'return err;' in builder and 'return -1;' not in builder
assert 'err = -ENOMEM;' in builder and 'err = -ENODEV;' in builder
assert 'eth->netdev[id] = NULL;\n\teth->mac[id] = NULL;' in s
code = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <string.h>
#include <stdlib.h>
typedef unsigned char u8;
#define EPROBE_DEFER 517
struct device_node { const char *property; int result; };
static int of_get_mac_address(struct device_node *np, u8 *addr) {(void)addr; return np->result;}
static bool of_property_present(struct device_node *np, const char *name) {return np->property && !strcmp(np->property,name);}
#define MTK_MAC_COUNT 2
struct mtk_mac {void *phylink;};
struct net_device {struct mtk_mac mac;};
struct mtk_eth {struct net_device *netdev[2];struct mtk_mac *mac[2];};
static int links,devices;
static void phylink_destroy(void *p) {assert(p && links>0);links--;free(p);}
static void free_netdev(struct net_device *p) {assert(p && devices>0);devices--;free(p);}
'''
code += h['function'](s, 'mtk_resolve_mac_identity')
code += h['function'](s, 'mtk_free_dev')
code += r'''
int main(void) {
 const char *bindings[] = {NULL,"nvmem-cells","nvmem-cell-names","mac-address","local-mac-address","address"};
 int errors[] = {0,-ENOENT,-ENODEV,-EINVAL,-EIO,-EPROBE_DEFER};
 u8 addr[6];
 for (unsigned b=0;b<6;b++) for (unsigned e=0;e<6;e++) {
  struct device_node np={bindings[b],errors[e]}; int wanted=errors[e];
  if (b && wanted == -ENOENT) wanted=-EINVAL;
  if (!b && wanted == -ENODEV) wanted=-ENOENT;
  assert(mtk_resolve_mac_identity(&np,addr)==wanted);
 }
 for (unsigned count=0;count<=2;count++) for (unsigned with_link=0;with_link<=1;with_link++) {
  struct mtk_eth eth={0};
  for (unsigned i=0;i<count;i++) {
   eth.netdev[i]=calloc(1,sizeof(*eth.netdev[i]));assert(eth.netdev[i]);devices++;
   eth.mac[i]=&eth.netdev[i]->mac;
   if (with_link) {eth.mac[i]->phylink=malloc(1);assert(eth.mac[i]->phylink);links++;}
  }
  assert(mtk_free_dev(&eth)==0);assert(!devices && !links);
  for(unsigned i=0;i<2;i++) assert(!eth.netdev[i] && !eth.mac[i]);
  assert(mtk_free_dev(&eth)==0); /* retry/cleanup cannot double-free */
 }
 return 0;
}
'''
with tempfile.TemporaryDirectory() as t:
    src = Path(t)/'identity.c'; exe = Path(t)/'identity'; src.write_text(code)
    subprocess.run(['cc','-std=c11','-Wall','-Werror','-fsanitize=address,undefined','-fno-sanitize-recover=all',str(src),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
print('PASS: 36 actual resolver cases and six partial-construction cleanup cases; no leaked phylinks, double-free or identity logging')
