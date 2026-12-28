#!/usr/bin/env python3
"""Execute actual DVFSRC provider selection and ICC zero-vote/error boundaries."""
import argparse
from pathlib import Path
import subprocess
import tempfile
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tree',type=Path,required=True);a=p.parse_args()
def block(s,anchor):
    start=s.index(anchor);opening=s.index('{',start);depth=1;i=opening+1
    while depth:
        depth += (s[i]=='{')-(s[i]=='}');i+=1
    return s[start:i]
s=(a.tree/'drivers/soc/mediatek/mtk-dvfsrc.c').read_text()
dvfs=block(s,'if (dvfsrc->dvfsrc_enable &&')
s=(a.tree/'drivers/interconnect/mediatek/mtk-emi.c').read_text()
icc=block(s,'if (!node->init_avg && !node->init_peak)')
source=r'''
#include <assert.h>
#include <string.h>
#include <stdint.h>
typedef uint32_t u32;
struct device_node { const char *compatible;int owned; };
struct device { struct device_node *of_node; };
struct dvfs { int dvfsrc_enable;struct device *dev; };
static int initializations;
static int of_property_read_bool(struct device_node *node,const char *s) { assert(!strcmp(s,"mediatek,linux-owned-policy"));return node && node->owned; }
static int of_device_is_compatible(struct device_node *node,const char *s) { return node && !strcmp(node->compatible,s); }
static void mt6890_dvfsrc_hw_init(struct dvfs *d) { assert(d->dvfsrc_enable);initializations++; }
#define dev_info(...) ((void)0)
static void policy(struct dvfs *dvfsrc) {
''' + dvfs + r'''
}
struct icc_node { u32 init_avg,init_peak; };
static int aggregate_calls,set_calls,aggregate_error,set_error;
static int emi_icc_aggregate(struct icc_node *node,u32 tag,u32 a,u32 p,u32 *avg,u32 *peak) {
 assert(node && !(tag|a|p|*avg|*peak));aggregate_calls++;return aggregate_error;
}
static int emi_icc_set(struct icc_node *a,struct icc_node *b) { assert(a==b);set_calls++;return set_error; }
static int initial_vote(struct icc_node *node) {
 int ret=0;
''' + icc + r'''
 return 0;
err: return ret;
}
int main(void) {
 struct device_node provider={"mediatek,mt6890-dvfsrc",1};struct device dev={&provider};struct dvfs d={1,&dev};
 policy(&d);assert(initializations==1);
 d.dvfsrc_enable=0;policy(&d);assert(initializations==1);d.dvfsrc_enable=1;
 provider.owned=0;policy(&d);assert(initializations==1);provider.owned=1;
 provider.compatible="unknown";policy(&d);assert(initializations==1);
 dev.of_node=0;policy(&d);assert(initializations==1);
 struct icc_node node={0,0};assert(initial_vote(&node)==0);assert(aggregate_calls==1&&set_calls==1);
 node.init_peak=1;assert(initial_vote(&node)==0);assert(aggregate_calls==1&&set_calls==1);
 node.init_peak=0;node.init_avg=1;assert(initial_vote(&node)==0);assert(aggregate_calls==1&&set_calls==1);
 node.init_avg=0;aggregate_error=-5;assert(initial_vote(&node)==-5);assert(aggregate_calls==2&&set_calls==1);
 aggregate_error=0;set_error=-6;assert(initial_vote(&node)==-6);assert(aggregate_calls==3&&set_calls==2);
 return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    f=Path(tmp)/'power.c';f.write_text(source);exe=Path(tmp)/'power'
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror',str(f),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
print('PASS: five DVFSRC policy cases and five ICC vote/error cases')
