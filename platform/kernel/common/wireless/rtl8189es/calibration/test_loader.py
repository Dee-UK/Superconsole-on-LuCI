"""Replay the actual owned loader block at explicit native firmware boundaries."""
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest

BASE = Path(__file__).resolve().parent
FIXTURE = runpy.run_path(str(BASE / 'test_profile.py'))
OPS = json.loads((BASE.parent / 'calibration-operations.json').read_text())
BLOCK = next(row['after'] for row in OPS['operations'] if 'const struct firmware *factory;' in row['after'])
CONTRACT = json.loads((BASE / 'contract-v1.json').read_text())
MODEL = r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "rtl8189es_factory.h"
#define _SUCCESS 1
#define _FAIL 0
#define RTW_INFO(...) ((void)0)
typedef unsigned char u8;
struct device { int present; };
struct function { struct device dev; };
typedef struct { struct function *func; } SDIO_DATA, *PSDIO_DATA;
struct dvobj { SDIO_DATA intf_data; };
typedef struct { struct rtl8189es_factory rtl8189es_factory; } HAL_DATA_TYPE;
typedef struct { struct dvobj dv; HAL_DATA_TYPE hal; } _adapter;
#define GET_HAL_DATA(a) (&(a)->hal)
#define adapter_to_dvobj(a) (&(a)->dv)
struct firmware { const unsigned char *data; unsigned long size; };
static unsigned char raw[128];
static struct firmware fw = { raw, sizeof(raw) };
static int property_calls, firmware_calls, releases, firmware_error;
static struct device *expected_device;
static u8 rtw_get_intf_type(_adapter *a) { (void)a; return 0; }
static int device_property_read_string(struct device *d, const char *key, const char **name) {
 assert(d==expected_device && !strcmp(key,@@PROPERTY@@)); property_calls++;
 if(!d->present)return -1;
 *name="realtek/synthetic-unit-calibration.bin"; return 0;
}
static int request_firmware_direct(const struct firmware **out, const char *name, struct device *d) {
 assert(d==expected_device && !strcmp(name,"realtek/synthetic-unit-calibration.bin")); firmware_calls++;
 if(firmware_error)return -1;
 *out=&fw; return 0;
}
static void release_firmware(const struct firmware *p) { assert(p==&fw); releases++; }
static u8 load(_adapter *padapter) {
@@BLOCK@@
 (void)hci_type; return rtn;
}
static void reset(_adapter *a, struct function *fn) {
 memset(a,0,sizeof(*a)); a->dv.intf_data.func=fn; expected_device=&fn->dev;
 property_calls=firmware_calls=releases=firmware_error=0; fn->dev.present=1; fw.size=128;
}
int main(int argc, char **argv) {
 assert(argc==2); FILE *f=fopen(argv[1],"rb"); assert(f); assert(fread(raw,1,sizeof(raw),f)==128); fclose(f);
 _adapter a; struct function fn;
 reset(&a,&fn); fn.dev.present=0;
 assert(load(&a)==_FAIL && property_calls==1 && !firmware_calls && !releases && !a.hal.rtl8189es_factory.loaded);
 reset(&a,&fn); firmware_error=1;
 assert(load(&a)==_FAIL && property_calls==1 && firmware_calls==1 && !releases && !a.hal.rtl8189es_factory.loaded);
 reset(&a,&fn); fw.size=127;
 assert(load(&a)==_FAIL && firmware_calls==1 && releases==1 && !a.hal.rtl8189es_factory.loaded);
 reset(&a,&fn); raw[0]^=1;
 assert(load(&a)==_FAIL && releases==1 && !a.hal.rtl8189es_factory.loaded); raw[0]^=1;
 reset(&a,&fn);
 assert(load(&a)==_SUCCESS && property_calls==1 && firmware_calls==1 && releases==1);
 assert(a.hal.rtl8189es_factory.loaded && !memcmp(a.hal.rtl8189es_factory.mac,raw+16,6));
 puts("PASS actual loader: native property selection, missing/invalid firmware refusal and balanced release");
}
'''


class NativeLoader(unittest.TestCase):
    def test_actual_loader_boundary_cases_and_failure_mutation(self):
        cal, rf = FIXTURE['record']()
        blob = FIXTURE['factory'].encode_verified(cal, cal, FIXTURE['fixture_mac'](), rf)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'profile').write_bytes(blob)
            for index, block in enumerate((BLOCK, BLOCK.replace('return _FAIL;', 'return _SUCCESS;', 1))):
                code, binary = root / f'loader{index}.c', root / f'loader{index}'
                code.write_text(MODEL.replace('@@BLOCK@@', block).replace(
                    '@@PROPERTY@@', json.dumps(CONTRACT['native-binding']['property'])))
                subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                                '-fsanitize=address,undefined', '-I' + str(BASE),
                                str(code), '-o', str(binary)], check=True)
                result = subprocess.run([str(binary), str(root / 'profile')], capture_output=True)
                if index:
                    self.assertNotEqual(result.returncode, 0, 'missing firmware must never be admitted')
                else:
                    self.assertEqual(result.returncode, 0, result.stderr.decode())
                    print(result.stdout.decode().strip())


if __name__ == '__main__':
    unittest.main()
