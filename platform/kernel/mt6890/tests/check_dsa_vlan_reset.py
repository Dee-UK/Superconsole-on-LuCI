#!/usr/bin/env python3
"""Execute native DSA VLAN decisions and bounded board reset timing, without hardware."""
import argparse
from pathlib import Path
import runpy
import subprocess
import tempfile

p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tree',type=Path,required=True);a=p.parse_args()
source=(a.tree/'drivers/net/dsa/mt7530.c').read_text();header=(a.tree/'drivers/net/dsa/mt7530.h').read_text()
function=runpy.run_path(str(Path(__file__).parent/'source_tools.py'))['function']

def check(code):
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'model.c';p.write_text(code);exe=Path(t)/'model'
        subprocess.run(['cc','-std=c11','-Wall','-Werror','-fsanitize=address,undefined','-fno-sanitize-recover=all',str(p),'-o',str(exe)],check=True)
        subprocess.run([str(exe)],check=True)

common=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
typedef uint32_t u32;typedef uint8_t u8;
#define BIT(n) (1U<<(n))
#define GENMASK(h,l) (((~0U)<<(l)) & (~0U>>(31-(h))))
#define EINVAL 22
#define dev_err(...) ((void)0)
'''
reset=r'''
struct device_node {bool has_assert,has_deassert;u32 assert_us,deassert_us;int assert_error,deassert_error;};
struct device {struct device_node *of_node;};struct mt7530_priv {struct device *dev;void *reset;};
static unsigned calls,waits;static u32 durations[2];static int levels[2];
static void *of_find_property(struct device_node *n,const char *s,void *unused){(void)unused;return (!strcmp(s,"reset-assert-us")?n->has_assert:n->has_deassert)?n:0;}
static int of_property_read_u32(struct device_node *n,const char *s,u32 *value){bool first=!strcmp(s,"reset-assert-us");int err=first?n->assert_error:n->deassert_error;if(err)return err;*value=first?n->assert_us:n->deassert_us;return 0;}
static void gpiod_set_value_cansleep(void *p,int value){assert(p==(void *)1 && calls<2);levels[calls++]=value;}
static void usleep_range(u32 low,u32 high){assert(high==low+100 && waits<2);durations[waits++]=low;}
'''
reset_main=r'''
int main(void){
 struct device_node node={0};struct device dev={.of_node=&node};struct mt7530_priv priv={.dev=&dev,.reset=(void *)1};
 assert(mt7530_external_reset(&priv)==0);assert(calls==2 && waits==1 && durations[0]==5000 && levels[0]==0 && levels[1]==1);
 node=(struct device_node){.has_assert=true,.has_deassert=true,.assert_us=30000,.deassert_us=500000};calls=waits=0;
 assert(mt7530_external_reset(&priv)==0);assert(calls==2 && waits==2 && durations[0]==30000 && durations[1]==500000);
 for(unsigned kind=0;kind<5;kind++){
  node=(struct device_node){.has_assert=true,.has_deassert=true,.assert_us=30000,.deassert_us=500000};
  if(kind==0)node.assert_us=0;
  if(kind==1)node.assert_us=1000001;
  if(kind==2)node.deassert_us=1000001;
  if(kind==3)node.assert_error=-517;
  if(kind==4)node.deassert_error=-5;
  calls=waits=0;int ret=mt7530_external_reset(&priv);assert(ret==(kind==3?-517:kind==4?-5:-EINVAL));assert(!calls && !waits);
 }
 return 0;
}
'''
check(common+reset+function(source,'mt7530_external_reset')+reset_main)
constants=header[header.index('#define MT7530_VAWD1'):header.index('/* Register for address age control */')]
entry=header[header.index('struct mt7530_hw_vlan_entry {'):header.index('static inline void mt7530_hw_vlan_entry_init')]
vlan=r'''
struct dsa_port {int index;bool cpu;struct dsa_port *cpu_dp;};
struct dsa_switch {struct dsa_port ports[7];};
struct mt7530_priv {struct dsa_switch *ds;void *dev;};
struct netlink_ext_ack {int unused;};
static u32 regs[2];static unsigned writes,aware,unaware;
static struct dsa_port *dsa_to_port(struct dsa_switch *ds,int port){assert(port>=0 && port<7);return &ds->ports[port];}
static bool dsa_port_is_cpu(struct dsa_port *p){return p->cpu;}
static void mt7530_write(struct mt7530_priv *p,u32 reg,u32 value){(void)p;assert(reg==MT7530_VAWD1 || reg==MT7530_VAWD2);regs[reg==MT7530_VAWD2]=value;writes++;}
static u32 mt7530_read(struct mt7530_priv *p,u32 reg){(void)p;assert(reg==MT7530_VAWD1 || reg==MT7530_VAWD2);return regs[reg==MT7530_VAWD2];}
static void mt7530_rmw(struct mt7530_priv *p,u32 reg,u32 mask,u32 value){mt7530_write(p,reg,(mt7530_read(p,reg)&~mask)|value);}
static void mt7530_port_set_vlan_aware(struct dsa_switch *d,int port){(void)d;aware|=BIT(port);}
static void mt7530_port_set_vlan_unaware(struct dsa_switch *d,int port){(void)d;unaware|=BIT(port);}
'''
vlan_main=r'''
int main(void){
 struct dsa_switch ds={0};struct mt7530_priv priv={.ds=&ds};
 for(int i=0;i<7;i++){ds.ports[i].index=i;ds.ports[i].cpu_dp=&ds.ports[5];}ds.ports[5].cpu=true;
 assert(mt7530_port_vlan_filtering(&ds,0,true,0)==0);assert(aware==(BIT(0)|BIT(5)));
 assert(mt7530_port_vlan_filtering(&ds,0,false,0)==0);assert(unaware==BIT(0));
 for(int port=0;port<7;port++)for(unsigned members=0;members<128;members++)for(unsigned untagged=0;untagged<2;untagged++){
  struct mt7530_hw_vlan_entry e={.port=port,.old_members=members,.untagged=untagged};regs[0]=0;regs[1]=0xaaaaaaaa;writes=0;
  mt7530_hw_vlan_add(&priv,&e);assert(writes==2);assert((regs[0]>>PORT_MEM_SHFT & PORT_MEM_MASK)==(members|BIT(port)));assert(regs[0]&VLAN_VALID);
  unsigned attr=(regs[1]>>(port*2))&3;assert(attr==(port==5?MT7530_VLAN_EGRESS_STACK:untagged?MT7530_VLAN_EGRESS_UNTAG:MT7530_VLAN_EGRESS_TAG));
  assert((regs[1]&~ETAG_CTRL_P_MASK(port))==(0xaaaaaaaaU&~ETAG_CTRL_P_MASK(port)));
  e.old_members=members|BIT(port);mt7530_hw_vlan_del(&priv,&e);
  assert((regs[0]>>PORT_MEM_SHFT & PORT_MEM_MASK)==(members&~BIT(port)));
  if(!(members&~BIT(port)))assert(!regs[0] && !regs[1]);
 }
 regs[0]=0;regs[1]=0x12345678;writes=0;struct mt7530_hw_vlan_entry invalid={.port=0};mt7530_hw_vlan_del(&priv,&invalid);assert(!writes && regs[1]==0x12345678);
 return 0;
}
'''
code=common+constants+entry+vlan
for n in ['mt7530_port_vlan_filtering','mt7530_hw_vlan_add','mt7530_hw_vlan_del']:code+=function(source,n)
check(code+vlan_main)
print('PASS: native VLAN CPU5 awareness; 1792 membership/tag/isolation/add/delete cases; invalid-entry refusal; default and E5 reset timings plus five no-I/O error paths; ASan/UBSan')
