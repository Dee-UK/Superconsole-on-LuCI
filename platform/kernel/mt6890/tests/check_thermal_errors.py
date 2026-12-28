#!/usr/bin/env python3
"""Exercise actual PMIC calibration/read callbacks with controlled ADC/NVMEM errors."""
import argparse
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
helpers = runpy.run_path(str(Path(__file__).with_name('source_tools.py')))
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--tree', type=Path, required=True)
a = p.parse_args()
s = (a.tree/'drivers/thermal/mediatek/pmic_temp.c').read_text()
code = r'''
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#define EPROBE_DEFER 517
#define IS_ERR(p) ((uintptr_t)(p) >= (uintptr_t)-4095)
#define dev_info(...) ((void)0)
#define pr_notice(...) ((void)0)
struct device { int unused; };
struct iio_channel { int unused; };
struct thermal_zone_device { void *data; };
static void *thermal_zone_device_priv(struct thermal_zone_device *tz) { return tz->data; }
static int adc_ret, adc_value, reads, fuse_ret;
static int iio_read_channel_processed(struct iio_channel *c, int *value) {
 assert(c && !IS_ERR(c)); reads++; *value=adc_value; return adc_ret;
}
typedef uint16_t u16;
'''
for name in ('pmic_cali_data','pmic_efuse_data','pmic_temp_info'):
    code += re.search(r'struct '+name+r' \{.*?^\};',s,re.M|re.S)[0]+'\n'
for name in ('pmic_raw_to_temp','mtktspmic_get_cali_data','pmic_get_temp'):
    code += helpers['function'](s,name)+'\n'
code += r'''
static int efuse(struct device *d,struct pmic_efuse_data *e,struct pmic_cali_data *c) {
 (void)d;(void)e;(void)c;return fuse_ret;
}
int main(void) {
 struct device dev={0};struct iio_channel channel={0};
 struct pmic_cali_data cal={.intercept=25000,.slope1=1000000,.slope2=-10000};
 struct pmic_efuse_data fuse={.id=1,.adc_cali_en=1,.degc_cali=50,.pmic_get_efuse=efuse};
 struct pmic_temp_info info={.dev=&dev,.cali_data=&cal,.efuse_data=&fuse,
 .chan_temp=&channel,.vcore_temp=&channel,.vproc_temp=&channel,.vgpu_temp=&channel};
 struct thermal_zone_device tz={.data=&info};int temp;
 int errors[]={-EIO,-EPROBE_DEFER,-ENODEV,-ETIMEDOUT};
 for(unsigned i=0;i<sizeof(errors)/sizeof(errors[0]);i++) {
   fuse_ret=errors[i];assert(mtktspmic_get_cali_data(&dev,&info)==errors[i]);
 }
 fuse_ret=0;assert(mtktspmic_get_cali_data(&dev,&info)==0);
 for(int id=0;id<4;id++) {
   cal.iio_chan_id=id;
   for(unsigned i=0;i<sizeof(errors)/sizeof(errors[0]);i++) {
     temp=12345;adc_ret=errors[i];assert(pmic_get_temp(&tz,&temp)==errors[i]);assert(temp==12345);
   }
   adc_ret=0;adc_value=100;assert(pmic_get_temp(&tz,&temp)==0);assert(temp==15000);
 }
 int previous=reads;cal.iio_chan_id=4;temp=12345;
 assert(pmic_get_temp(&tz,&temp)==-EINVAL);assert(temp==12345 && reads==previous);
 cal.iio_chan_id=0;info.chan_temp=(void *)(intptr_t)-ENODEV;
 assert(pmic_get_temp(&tz,&temp)==-EINVAL);assert(temp==12345 && reads==previous);
 puts("PASS: 4 efuse errors, calibration success, 16 ADC errors, 4 valid samples, 2 invalid channels");
 return 0;
}
'''
with tempfile.TemporaryDirectory() as temp:
    f=Path(temp)/'thermal.c';f.write_text(code);exe=Path(temp)/'thermal'
    subprocess.run(['cc','-std=c11','-Wall','-Werror','-fsanitize=address,undefined','-fno-sanitize-recover=all',str(f),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
