#!/usr/bin/env python3
"""Execute actual MED resource handling across feature, DT and I/O failures."""
import argparse
from pathlib import Path
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--tree', type=Path, required=True)
a = p.parse_args()
s = (a.tree/'drivers/misc/mediatek/medmcu/rv33/medmcu_helper.c').read_text()
start = s.index('#if ENABLE_MEDMCU_SUSPEND_RESUME\n\tres = platform_get_resource(pdev, IORESOURCE_MEM, 28);')
end = s.index('\n\tof_property_read_u32', start)
actual = s[start:end]
assert 'of_machine_is_compatible' not in actual
code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#define ENABLE_MEDMCU_SUSPEND_RESUME 1
#define IS_ENABLED(x) (x)
#define IORESOURCE_MEM 1
#define pr_notice(...) ((void)0)
#define pr_debug(...) ((void)0)
#define pr_err(...) ((void)0)
struct device_node { bool short_map; };
struct device { struct device_node *of_node; };
struct platform_device { struct device dev; };
struct resource { bool failed; };
static struct { void *infra_clk; } scpreg;
static struct resource resource;
static int resource_mode, maps;
static struct resource *platform_get_resource(struct platform_device *p, int type, int index) {
 assert(p && type==IORESOURCE_MEM && index==28);
 return resource_mode ? &resource : 0;
}
#ifndef MED_V2
static bool of_property_read_bool(struct device_node *node, const char *prop) {
 assert(!strcmp(prop,"mediatek,short-resource-map"));return node && node->short_map;
}
#endif
static void *devm_ioremap_resource(struct device *dev, struct resource *res) {
 assert(dev);maps++;return !res || res->failed ? (void *)(intptr_t)-22 : (void *)&resource;
}
#define IS_ERR(p) ((intptr_t)(p)<0)
static int probe(struct platform_device *pdev) {
 struct device *dev=&pdev->dev;struct resource *res;
''' + actual + r'''
 return 0;
}
int main(void) {
 for(int selected=0;selected<3;selected++) for(int mode=0;mode<3;mode++) {
  struct device_node node={selected==1};struct platform_device p={{selected==2?0:&node}};
  resource_mode=mode;resource.failed=mode==2;maps=0;scpreg.infra_clk=(void *)&resource;
  bool skip=false;
#ifndef MED_V2
  skip=CONFIG_MTK_MEDMCU_V1_SHORT_RESOURCES && selected==1 && mode==0;
#endif
  int result=probe(&p);
  assert(maps==!skip);
  assert(result==(skip || mode==1 ? 0 : -1));
  if(skip) assert(!scpreg.infra_clk);
 }
 return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp)/'resources.c'; src.write_text(code)
    for short in (0, 1):
        for v2 in (False, True):
            exe = Path(tmp)/f'resources-{short}-{v2}'
            flags = ['-DMED_V2'] if v2 else []
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-fsanitize=address,undefined',
                            '-fno-sanitize-recover=all',
                            f'-DCONFIG_MTK_MEDMCU_V1_SHORT_RESOURCES={short}',
                            *flags, str(src), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True)
print('PASS: actual MED resource branch: 36 Kconfig/DT/MED-v1/v2/resource/error cases; ASan/UBSan')
