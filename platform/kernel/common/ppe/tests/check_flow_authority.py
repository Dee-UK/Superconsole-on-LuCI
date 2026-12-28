#!/usr/bin/env python3
"""Execute the real native Ethernet/WED dispatch and serialized flow command code."""
import argparse
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

BASE = Path(__file__).resolve().parents[1]
function = runpy.run_path(str(BASE.parents[1]/'mt6890/tests/source_tools.py'))['function']
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--tree', type=Path, required=True)
a = p.parse_args()
eth = (a.tree/'drivers/net/ethernet/mediatek/mtk_ppe_offload.c').read_text()
wed = (a.tree/'drivers/net/ethernet/mediatek/mtk_wed.c').read_text()
netdev = (a.tree/'include/linux/netdevice.h').read_text()
flow = (a.tree/'include/net/flow_offload.h').read_text()


def enum(text, name):
    pattern = r'enum '+re.escape(name)+r'\s*\{[^}]*\};'
    matches = re.findall(pattern, text)
    if len(matches) != 1:
        raise ValueError('flow API enum differs: '+name)
    return matches[0]


code = r'''
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdbool.h>
#define EPROBE_DEFER 517
''' + enum(netdev, 'tc_setup_type') + '\n' + enum(flow, 'flow_cls_command') + r'''
struct net_device {int marker;};
struct mtk_eth {int marker;};
struct mtk_wed_hw {int marker;};
struct mtk_wed_device {struct mtk_wed_hw *hw;};
struct flow_cls_offload {enum flow_cls_command command;};
static unsigned eth_calls,wed_calls,replaces,destroys,stats,locks,unlocks,held;
static int error,mtk_flow_offload_mutex;
static struct net_device *expected_dev;
static struct mtk_wed_hw *expected_hw;
static void *expected_data;
static struct mtk_eth *expected_eth;
static struct flow_cls_offload *expected_cls;
static int expected_ppe;
static bool mtk_wed_is_v1(struct mtk_wed_hw *h){assert(h==expected_hw);return h->marker==1;}
static void mutex_lock(int *m){assert(m==&mtk_flow_offload_mutex&&!held);held=1;locks++;}
static void mutex_unlock(int *m){assert(m==&mtk_flow_offload_mutex&&held);held=0;unlocks++;}
static int mtk_eth_setup_tc_block(struct net_device *d,void *data){assert(d==expected_dev&&data==expected_data);eth_calls++;return error;}
static int mtk_wed_setup_tc_block(struct mtk_wed_hw *h,struct net_device *d,void *data){assert(h==expected_hw&&d==expected_dev&&data==expected_data);wed_calls++;return error;}
static int mtk_flow_offload_replace(struct mtk_eth *e,struct flow_cls_offload *c,int i){assert(held&&e==expected_eth&&c==expected_cls&&i==expected_ppe);replaces++;return error;}
static int mtk_flow_offload_destroy(struct mtk_eth *e,struct flow_cls_offload *c){assert(held&&e==expected_eth&&c==expected_cls);destroys++;return error;}
static int mtk_flow_offload_stats(struct mtk_eth *e,struct flow_cls_offload *c){assert(held&&e==expected_eth&&c==expected_cls);stats++;return error;}
''' + function(eth, 'mtk_eth_setup_tc') + '\n' + function(wed, 'mtk_wed_setup_tc') + '\n' + \
    function(eth, 'mtk_flow_offload_cmd') + r'''
int main(void) {
 struct net_device d={17};struct mtk_wed_hw hw={19};struct mtk_wed_device wed={&hw};
 struct mtk_eth e={23};struct flow_cls_offload cls={0};
 expected_dev=&d;expected_hw=&hw;expected_data=&cls;expected_eth=&e;expected_cls=&cls;
 int errors[]={0,-EIO,-ENOMEM,-EPROBE_DEFER};
 for(unsigned version=1;version<=2;version++)for(unsigned n=0;n<4;n++)for(int type=-1;type<128;type++) {
  hw.marker=version;
  error=errors[n];eth_calls=wed_calls=0;
  assert(mtk_eth_setup_tc(&d,type,&cls)==(type==TC_SETUP_FT?error:-EOPNOTSUPP));
  assert(mtk_wed_setup_tc(&wed,&d,type,&cls)==(type==TC_SETUP_FT&&version!=1?error:-EOPNOTSUPP));
  assert(eth_calls==(type==TC_SETUP_FT)&&wed_calls==(type==TC_SETUP_FT&&version!=1));
 }
 for(unsigned n=0;n<4;n++)for(int cmd=-1;cmd<16;cmd++)for(int ppe=0;ppe<2;ppe++) {
  error=errors[n];cls.command=cmd;expected_ppe=ppe;
  replaces=destroys=stats=locks=unlocks=held=0;
  int valid=cmd==FLOW_CLS_REPLACE||cmd==FLOW_CLS_DESTROY||cmd==FLOW_CLS_STATS;
  assert(mtk_flow_offload_cmd(&e,&cls,ppe)==(valid?error:-EOPNOTSUPP));
  assert(replaces==(cmd==FLOW_CLS_REPLACE)&&destroys==(cmd==FLOW_CLS_DESTROY)&&stats==(cmd==FLOW_CLS_STATS));
  assert(locks==1&&unlocks==1&&!held);
 }
 return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    src, exe = Path(tmp)/'flow.c', Path(tmp)/'flow'
    src.write_text(code)
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                    str(src), '-o', str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
    # Restore only the two predecessor setup cases in the disposable harness.
    # The exact same authority assertions must reject ordinary TC admission.
    assert code.count('\tcase TC_SETUP_FT:') == 2
    src.write_text(code.replace('\tcase TC_SETUP_FT:', '\tcase TC_SETUP_BLOCK:\n\tcase TC_SETUP_FT:'))
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                    str(src), '-o', str(exe)], check=True)
    predecessor = subprocess.run([str(exe)], capture_output=True)
    if predecessor.returncode == 0 or b'assert' not in predecessor.stderr.lower():
        raise ValueError('authority test did not reject predecessor TC block admission')
print('PASS: actual Ethernet/WED dispatch, 2064 setup/error/version cases reject all non-flowtable origins and preserve WED-v1 refusal; '
      '136 serialized flow-command/error cases permit binding only for REPLACE, preserve destroy/stats/errors; '
      'predecessor rejected; ASan/UBSan; no provider, packet or register operation')
