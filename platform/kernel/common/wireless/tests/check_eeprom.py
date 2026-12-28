#!/usr/bin/env python3
"""Execute actual mt76/mt7915 EEPROM functions against firmware/provider failures."""
import argparse
from pathlib import Path
import runpy
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--tree', type=Path, required=True)
a = p.parse_args()
base = Path(__file__).resolve().parents[3]
function = runpy.run_path(str(base/'mt6890/tests/source_tools.py'))['function']
core = (a.tree/'drivers/net/wireless/mediatek/mt76/eeprom.c').read_text()
radio = (a.tree/'drivers/net/wireless/mediatek/mt76/mt7915/eeprom.c').read_text()
code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#define EPROBE_DEFER 517
typedef uint8_t u8;
#define GFP_KERNEL 0
#define ETH_ALEN 6
#define MT_EE_MAC_ADDR 4
#define dev_err(...) ((void)0)
#define dev_warn(...) ((void)0)
#define dev_info(...) ((void)0)
struct device_node {unsigned properties;};
struct device {struct device_node *of_node;};
struct mt76_dev {struct device *dev;struct {void *data;int size;} eeprom;};
struct mt76_phy {struct mt76_dev *dev;unsigned char macaddr[6];};
struct mt7915_dev {struct mt76_dev mt76;struct mt76_phy mphy;int phy;bool flash_mode;};
struct firmware {const unsigned char *data;size_t size;};
enum { FIRMWARE=1, DATA=2, MTD=4, EEPROM_CELL=8, MAC_PROP=16, MAC_CELL=32 };
static int count_strings,read_error,request_error,mac_error,legacy_error,load_error,precal_error;
static bool null_firmware,null_data,allocation_error;
static size_t firmware_size,expected_size;
static const char *firmware_name;
static unsigned requests,releases,randoms,legacy_calls,precal,parsed;
static unsigned char *payload;
static struct firmware firmware;
static bool of_property_present(struct device_node *np,const char *name) {
 if(!np)return false;
 if(!strcmp(name,"mediatek,eeprom-firmware"))return np->properties&FIRMWARE;
 if(!strcmp(name,"mediatek,eeprom-data"))return np->properties&DATA;
 if(!strcmp(name,"mediatek,mtd-eeprom"))return np->properties&MTD;
 if(!strcmp(name,"mac-address"))return np->properties&MAC_PROP;
 assert(!strcmp(name,"local-mac-address")||!strcmp(name,"address"));return false;
}
static int of_property_match_string(struct device_node *np,const char *prop,const char *value) {
 assert(!strcmp(prop,"nvmem-cell-names"));if(!np)return -EINVAL;
 return np->properties&(!strcmp(value,"eeprom")?EEPROM_CELL:MAC_CELL)?0:-ENODATA;
}
static int of_property_count_strings(struct device_node *np,const char *name) {
 assert(np&&of_property_present(np,name));return count_strings;
}
static int of_property_read_string(struct device_node *np,const char *name,const char **out) {
 assert(np&&of_property_present(np,name));if(read_error)return read_error;*out=firmware_name;return 0;
}
static int request_firmware(const struct firmware **out,const char *name,struct device *dev) {
 assert(dev&&name);requests++;if(request_error)return request_error;
 payload=malloc(firmware_size?firmware_size:1);assert(payload);memset(payload,0xa5,firmware_size);
 firmware=(struct firmware){.data=null_data?NULL:payload,.size=firmware_size};
 *out=null_firmware?NULL:&firmware;return 0;
}
static void release_firmware(const struct firmware *fw) {
 assert(!fw||fw==&firmware);releases++;free(payload);payload=NULL;
}
static void *devm_kzalloc(struct device *dev,int len,int flags) {
 assert(dev&&len>0&&!flags);return allocation_error?NULL:calloc(1,len);
}
static int mt76_get_of_eeprom(struct mt76_dev *dev,void *eep,int len) {
 assert(dev&&eep&&len>0);legacy_calls++;return legacy_error;
}
static int of_get_mac_address(struct device_node *np,unsigned char *addr) {
 (void)np;if(!mac_error){memset(addr,0x22,6);addr[0]=2;}return mac_error;
}
static bool is_valid_ether_addr(const unsigned char *a) {
 unsigned char bits=0;for(unsigned i=0;i<6;i++)bits|=a[i];return bits&&!(a[0]&1);
}
static void eth_random_addr(unsigned char *a) {randoms++;memset(a,0x44,6);a[0]=2;}
static uint16_t mt7915_eeprom_size(struct mt7915_dev *dev){assert(dev);return expected_size;}
static const char *mt7915_eeprom_name(struct mt7915_dev *dev){assert(dev);return "default.bin";}
static int mt7915_eeprom_load(struct mt7915_dev *dev){assert(dev);return load_error;}
static int mt7915_eeprom_load_precal(struct mt7915_dev *dev){assert(dev);precal++;return precal_error;}
static void mt7915_eeprom_parse_hw_cap(struct mt7915_dev *dev,void *phy){assert(dev&&phy);parsed++;}
''' + '\n'.join(function(core, name) for name in
               ('mt76_get_eeprom_firmware', 'mt76_eeprom_init', 'mt76_eeprom_override')) + '\n' + \
    '\n'.join(function(radio, name) for name in
              ('mt7915_eeprom_load_default', 'mt7915_eeprom_init')) + r'''
static void reset(void) {
 count_strings=1;read_error=request_error=mac_error=legacy_error=load_error=precal_error=0;
 null_firmware=null_data=allocation_error=false;firmware_size=expected_size=3584;
 firmware_name="mediatek/calibration/radio-2g.bin";
 requests=releases=randoms=legacy_calls=precal=parsed=0;assert(!payload);
}
int main(void) {
 struct device_node node={.properties=FIRMWARE};struct device device={.of_node=&node};
 struct mt76_dev dev={.dev=&device};unsigned char dest[4096];
 for(unsigned bits=0;bits<8;bits++) {
  reset();node.properties=FIRMWARE|(bits&1?DATA:0)|(bits&2?MTD:0)|(bits&4?EEPROM_CELL:0);
  memset(dest,0x55,sizeof(dest));int ret=mt76_get_eeprom_firmware(&dev,dest,3584);
  assert(ret==(bits?-EINVAL:0));assert(requests==!bits&&releases==!bits);
  for(unsigned n=0;n<sizeof(dest);n++)assert(dest[n]==(!bits&&n<3584?0xa5:0x55));
 }
 node.properties=FIRMWARE;
 const char *names[]={"","/etc/calibration","../radio.bin","a/../b","a//b","a\\b"};
 for(unsigned n=0;n<sizeof(names)/sizeof(*names);n++) {
  reset();firmware_name=names[n];assert(mt76_get_eeprom_firmware(&dev,dest,3584)==-EINVAL);assert(!requests);
 }
 char longname[257];memset(longname,'a',256);longname[256]=0;
 reset();firmware_name=longname;assert(mt76_get_eeprom_firmware(&dev,dest,3584)==-EINVAL&&!requests);
 for(int count=-EILSEQ;count<=2;count++)if(count!=1) {
  reset();count_strings=count;assert(mt76_get_eeprom_firmware(&dev,dest,3584)==-EINVAL&&!requests);
 }
 reset();read_error=-EILSEQ;assert(mt76_get_eeprom_firmware(&dev,dest,3584)==-EILSEQ&&!requests);
 int errors[]={-ENOENT,-EPROBE_DEFER,-EIO,-ENOMEM};
 for(unsigned n=0;n<4;n++) {
  reset();request_error=errors[n];assert(mt76_eeprom_init(&dev,3584)==errors[n]);
  assert(requests==1&&!releases&&!legacy_calls);free(dev.eeprom.data);
 }
 for(unsigned size=0;size<5;size++) {
  size_t lengths[]={0,1,3583,3584,3585};reset();firmware_size=lengths[size];
  int ret=mt76_eeprom_init(&dev,3584);assert(ret==(size==3?1:-EINVAL));
  assert(requests==1&&releases==1&&!legacy_calls);free(dev.eeprom.data);
 }
 for(unsigned missing=0;missing<2;missing++) {
  reset();null_firmware=missing;null_data=!missing;
  assert(mt76_get_eeprom_firmware(&dev,dest,3584)==-EINVAL&&releases==1);
 }
 reset();allocation_error=true;assert(mt76_eeprom_init(&dev,3584)==-ENOMEM&&!requests);
 for(unsigned n=0;n<4;n++) {
  reset();node.properties=0;legacy_error=errors[n];assert(mt76_eeprom_init(&dev,3584)==0);
  assert(!requests&&legacy_calls==1);free(dev.eeprom.data);
 }
 reset();assert(mt76_eeprom_init(&dev,3584)==1&&legacy_calls==1);free(dev.eeprom.data);
 struct mt76_phy phy={.dev=&dev};
 for(unsigned bits=0;bits<4;bits++)for(unsigned invalid=0;invalid<3;invalid++)for(unsigned e=0;e<4;e++) {
  reset();node.properties=FIRMWARE|(bits&1?MAC_PROP:0)|(bits&2?MAC_CELL:0);
  memset(phy.macaddr,invalid==1?0:0x22,6);phy.macaddr[0]=invalid==2?1:phy.macaddr[0];
  mac_error=errors[e];int ret=mt76_eeprom_override(&phy);
  assert(ret==(mac_error==-EPROBE_DEFER||bits?mac_error:invalid?-EINVAL:0));assert(!randoms);
 }
 reset();node.properties=FIRMWARE;assert(!mt76_eeprom_override(&phy)&&!randoms);
 reset();node.properties=0;mac_error=-ENODEV;memset(phy.macaddr,0,6);assert(!mt76_eeprom_override(&phy)&&randoms==1);
 struct mt7915_dev radio={.mt76={.dev=&device},.mphy={.dev=&dev}};
 radio.mt76.eeprom.data=dest;
 for(unsigned n=0;n<2;n++)for(int delta=-1;delta<=1;delta++) {
  reset();expected_size=n?4096:3584;firmware_size=expected_size+delta;
  memset(dest,0x55,sizeof(dest));radio.flash_mode=false;
  int ret=mt7915_eeprom_load_default(&radio);
  assert(ret==(delta<0?-EINVAL:0)&&requests==1&&releases==1&&radio.flash_mode==(delta>=0));
  for(unsigned i=0;i<sizeof(dest);i++)assert(dest[i]==(delta>=0&&i<expected_size?0xa5:0x55));
 }
 for(unsigned n=0;n<4;n++) {
  reset();node.properties=FIRMWARE;load_error=errors[n];
  assert(mt7915_eeprom_init(&radio)==errors[n]&&!requests&&!precal&&!parsed);
 }
 reset();node.properties=FIRMWARE;load_error=-EINVAL;
 assert(mt7915_eeprom_init(&radio)==-EINVAL&&!requests&&!precal&&!parsed);
 reset();node.properties=0;load_error=-EINVAL;assert(!mt7915_eeprom_init(&radio));
 assert(requests==1&&releases==1&&precal==1&&parsed==1);
 reset();node.properties=FIRMWARE;mac_error=-ENODEV;dest[MT_EE_MAC_ADDR]=2;
 assert(!mt7915_eeprom_init(&radio)&&!requests&&precal==1&&parsed==1&&!randoms);
 for(unsigned n=0;n<4;n++) {
  reset();node.properties=FIRMWARE;precal_error=errors[n];
  assert(mt7915_eeprom_init(&radio)==errors[n]&&precal==1&&!parsed&&!requests);
 }
 return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp)/'eeprom.c'; src.write_text(code)
    exe = Path(tmp)/'eeprom'
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                    str(src), '-o', str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print('PASS: actual mt76/mt7915 EEPROM firmware source, exclusivity, name/count, '
      'size/copy bounds, allocation/provider errors/defer, release paths, invalid MAC '
      'and explicit-source no-fallback; legacy selection preserved; ASan/UBSan')
