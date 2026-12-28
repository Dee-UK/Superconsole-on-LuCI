#!/usr/bin/env python3
"""Compile the actual reconciled source boundaries against deterministic stubs."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--tree', type=Path, required=True)
a = p.parse_args()
s = (a.tree/'drivers/misc/mediatek/eccci/modem_sys1.c').read_text()
start = s.index('\tif (of_property_read_bool(md->plat_dev->dev.of_node, "mediatek,hw-remap-sync")) {')
end = s.index('\n\t}',start)+3
block = s[start:end]
assert s.index('ret = md->hw_info->plat_ptr->start_platform(md);') < start < s.index('ret = md->hw_info->plat_ptr->power_on(md);')
c = (a.tree/'drivers/misc/mediatek/ccmni/ccmni.c').read_text()
helper = re.search(r'static unsigned long ccmni_total_rx_dropped\(.*?\n\}',c,re.S)[0]
# Counted sysctl retains its sole live entry and queue initialisation.
table = re.search(r'static struct ctl_table tcp_pacing_table\[\] = \{.*?\n\};',c,re.S)[0]
assert '{}' not in table and table.count('.procname') == 1
assert 'ctlb->ccci_ops->ccci_net_init(dev->name);' in c
source = r'''
#include <assert.h>
#include <string.h>
struct arm_smccc_res { unsigned long a0; };
struct device_node { int remap; };
struct platform_device { struct { struct device_node *of_node; } dev; };
struct modem { struct platform_device *plat_dev; };
static int calls;
#define CCCI_BOOTUP_LOG(...) ((void)0)
#define MTK_SIP_KERNEL_CCCI_CONTROL 0x82000505
#define MD_HW_REMAP_SYNC 8
static int of_property_read_bool(struct device_node *node,const char *value) { assert(!strcmp(value,"mediatek,hw-remap-sync")); return node && node->remap; }
static void arm_smccc_smc(unsigned long cmd, unsigned long op, unsigned long a,
 unsigned long b, unsigned long c, unsigned long d, unsigned long e,
 unsigned long f, struct arm_smccc_res *res) {
 assert(cmd==MTK_SIP_KERNEL_CCCI_CONTROL && op==8);
 assert(!(a|b|c|d|e|f)); res->a0=0; calls++;
}
static void remap(struct modem *md) {
''' + block + r'''
}
struct net_device { unsigned long total; };
struct rtnl_link_stats64 { unsigned long rx_dropped; };
static struct rtnl_link_stats64 *dev_get_stats(struct net_device *dev,struct rtnl_link_stats64 *storage) {
 storage->rx_dropped=dev->total; return storage;
}
''' + helper + r'''
int main(void) {
 struct device_node node={1};struct platform_device platform={{&node}};struct modem md={&platform};
 remap(&md); assert(calls==1);
 node.remap=0;remap(&md);assert(calls==1);
 platform.dev.of_node=0;remap(&md);assert(calls==1);
 struct net_device dev={0}; assert(ccmni_total_rx_dropped(&dev)==0);
 dev.total=19; assert(ccmni_total_rx_dropped(&dev)==19);
 return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    f=Path(tmp)/'boundary.c';f.write_text(source)
    exe=Path(tmp)/'boundary'
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror',str(f),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
print('PASS: selected/unselected/missing-node firmware remap isolation, native drop reporting, pacing and startup ordering')
