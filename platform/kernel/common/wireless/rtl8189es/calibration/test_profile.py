#!/usr/bin/env python3
"""Exercise factory encoder and the actual C decoder/driver HAL adapter together."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

D = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('factory', D/'profile.py')
factory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(factory)


def fixture_mac(first=2):
    return ':'.join(f'{v:02x}' for v in (first, 17, 34, 51, 68, 85))


def record():
    arrays = ['2b'*14, '22'*14, '2f'*7+'2e'*7, '2c'*14, '00'*14, '11'*14, '11'*14]
    lines = arrays + ['22', '31']
    cal = ('\n'.join(lines)+'\n').encode()
    rf = ('\n'.join('    '+n+': '+v for n, v in zip(factory.FIELDS, lines))+'\n').encode()
    return cal, rf


class FactoryIntegration(unittest.TestCase):
    def test_actual_C_decoder_identity_shadow_and_all_channel_power(self):
        cal, rf = record()
        blob = factory.encode(cal, fixture_mac(), rf)
        self.assertEqual(blob[22:24], bytes([22, 31]))  # Decimal stock scalars.
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p/'profile').write_bytes(blob)
            (p/'fixture.c').write_text(r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#include "rtl8189es_factory.h"
#define EEPROM_XTAL_88E 0xb9
#define EEPROM_THERMAL_METER_88E 0xba
#define EEPROM_MAC_ADDR_88ES 0x11a
typedef struct {
 struct rtl8189es_factory rtl8189es_factory;
 unsigned char efuse_eeprom_data[512], EEPROMMACAddr[6];
 unsigned char crystal_cap, eeprom_thermal_meter;
 struct { struct { int is_apk_thermal_meter_ignore; } rf_calibrate_info; } odmpriv;
 unsigned char Index24G_CCK_Base[4][14], Index24G_BW40_Base[4][14];
 signed char CCK_24G_Diff[4][4], OFDM_24G_Diff[4][4];
 signed char BW20_24G_Diff[4][4], BW40_24G_Diff[4][4];
} HAL_DATA_TYPE;
#include "rtl8189es_factory_adapter.h"
int main(int argc, char **argv) {
 unsigned char raw[128], corrupt[128]; HAL_DATA_TYPE h; unsigned i;
 assert(argc==2); FILE *f=fopen(argv[1],"rb"); assert(f);
 assert(fread(raw,1,sizeof(raw),f)==128); fclose(f);
 memset(&h,0,sizeof(h)); assert(!rtl8189es_factory_decode(&h.rtl8189es_factory,raw,128));
 assert(h.rtl8189es_factory.loaded && h.rtl8189es_factory.thermal==22 && h.rtl8189es_factory.crystal==31);
 memset(h.efuse_eeprom_data,0xff,sizeof(h.efuse_eeprom_data));
 rtl8189es_factory_seed(&h); rtl8189es_factory_identity(&h);
 assert(h.crystal_cap==31 && h.eeprom_thermal_meter==22);
 assert(!memcmp(h.EEPROMMACAddr,raw+16,6));
 assert(!memcmp(h.efuse_eeprom_data+0x11a,raw+16,6));
 assert(h.efuse_eeprom_data[0x18]==46); /* group6..8 conservative seed */
 memset(h.Index24G_BW40_Base,7,sizeof(h.Index24G_BW40_Base));
 rtl8189es_factory_power(&h);
 for(i=0;i<14;i++) {
  assert(h.Index24G_CCK_Base[0][i]==43);
  assert(h.Index24G_BW40_Base[0][i]==(i<7?47:46));
  assert(h.Index24G_BW40_Base[1][i]==7); /* Do not invent a second RF path. */
 }
 assert(h.BW20_24G_Diff[0][0]==1 && h.OFDM_24G_Diff[0][0]==1);
 assert(h.BW40_24G_Diff[0][0]==0 && h.CCK_24G_Diff[0][0]==0);
 assert(rtl8189es_factory_decode(&h.rtl8189es_factory,raw,127));
 for(i=0;i<128;i++) {
  memcpy(corrupt,raw,128);
  if(i<16 || i>=122) {corrupt[i]^=128; assert(rtl8189es_factory_decode(&h.rtl8189es_factory,corrupt,128));}
 }
 memcpy(corrupt,raw,128);corrupt[16]|=1;assert(rtl8189es_factory_decode(&h.rtl8189es_factory,corrupt,128));
 memcpy(corrupt,raw,128);memset(corrupt+16,0,6);assert(rtl8189es_factory_decode(&h.rtl8189es_factory,corrupt,128));
 memcpy(corrupt,raw,128);corrupt[24]=64;assert(rtl8189es_factory_decode(&h.rtl8189es_factory,corrupt,128));
 memcpy(corrupt,raw,128);corrupt[94]=0x22;assert(rtl8189es_factory_decode(&h.rtl8189es_factory,corrupt,128));
 puts("PASS actual factory decoder/HAL identity/RAM shadow/all14 channels and invalid records");
}
''')
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-fsanitize=address,undefined', '-I'+str(D),
                            str(p/'fixture.c'), '-o', str(p/'fixture')], check=True)
            subprocess.run([str(p/'fixture'), str(p/'profile')], check=True)

    def test_stock_mismatch_and_unsupported_corrections_refused(self):
        cal, rf = record()
        for bad in [cal[:-1]+b'\nextra\n', cal.replace(b'2b', b'ff', 1),
                    cal.replace(b'00'*14, b'01'*14), cal.replace(b'11'*14, b'12'*14)]:
            with self.assertRaises(ValueError):
                factory.encode(bad, fixture_mac(), rf)
        with self.assertRaises(ValueError):
            factory.encode(cal, fixture_mac(1), rf)


if __name__ == '__main__':
    unittest.main()
