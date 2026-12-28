#!/usr/bin/env python3
"""Execute the actual CCCI ioctl case with full/partial copy faults and valid calls."""
import argparse
from pathlib import Path
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--tree', type=Path, required=True)
a = p.parse_args()
s = (a.tree/'drivers/misc/mediatek/eccci/fsm/ccci_fsm_ioctl.c').read_text()
start = s.index('\tcase CCCI_IOC_DL_TRAFFIC_CONTROL:')
end = s.index('\n#ifdef CONFIG_MTK_SIM_LOCK_POWER_ON_WRITE_PROTECT', start)
actual = s[start:end]
code = r'''
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <string.h>
#define __user
#define CCCI_IOC_DL_TRAFFIC_CONTROL 7
#define CCCI_ERROR_LOG(...) (errors++)
static unsigned missing, errors, copies;
static unsigned copy_from_user(void *dest,const void *src,size_t size) {
 assert(size==sizeof(unsigned int));assert(missing<=size);copies++;
 memcpy(dest,src,size-missing);return missing;
}
static int control(unsigned long arg) {
 int ret=123,data=0x55555555;
 switch(CCCI_IOC_DL_TRAFFIC_CONTROL) {
''' + actual + r'''
 }
 return ret;
}
int main(void) {
 unsigned values[]={0,1,2,0xffffffff};
 for(unsigned n=0;n<4;n++)for(unsigned fault=0;fault<=4;fault++) {
  missing=fault;errors=copies=0;
  int ret=control((unsigned long)(uintptr_t)&values[n]);
  assert(ret==(fault?-EFAULT:0));assert(copies==1&&errors==!!fault);
 }
 return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp)/'ccci-copy.c'; src.write_text(code)
    exe = Path(tmp)/'ccci-copy'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                    str(src), '-o', str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print('PASS: actual CCCI ioctl: 16 full/partial copy faults return EFAULT; four valid legacy requests unchanged; ASan/UBSan; no queue-control capability claimed')
