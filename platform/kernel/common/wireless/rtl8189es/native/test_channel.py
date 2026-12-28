"""Exercise the actual owned channel callback at the native cfg80211 boundary."""
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest

BASE = Path(__file__).resolve().parent
extract = runpy.run_path(str(BASE / 'test_lifecycle.py'))['function']
operations = json.loads((BASE.parent / 'native-operations.json').read_text())['operations']
body = extract(next(row['after'] for row in operations if '.get_channel =' in row['after']),
               'rtl8189es_cfg80211_get_channel')
MODEL = r'''
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#define _SUCCESS 1
struct wiphy { int marker; };
struct cfg80211_chan_def { int marker; };
typedef struct { struct {unsigned char cur_channel,cur_bwmode,cur_ch_offset;} mlmeextpriv;
 struct {struct {int ht_option;}htpriv;}mlmepriv; } _adapter;
struct net_device {_adapter *adapter;};
struct wireless_dev {struct net_device *netdev;};
#define rtw_netdev_priv(n) ((n)->adapter)
static int calls, fail, expected_ht;
static struct wiphy *expected_phy;
static int rtw_chbw_to_cfg80211_chan_def(struct wiphy *phy,struct cfg80211_chan_def *out,
 unsigned char channel,unsigned char bw,unsigned char offset,int ht) {
 assert(phy==expected_phy && channel==6 && bw==1 && offset==2 && ht==expected_ht);
 calls++;if(fail)return 0;out->marker=99;return _SUCCESS;
}
@@BODY@@
int main(void) {
 _adapter a={.mlmeextpriv={6,1,2}};struct net_device net={&a};
 struct wireless_dev dev={&net},empty={0};struct wiphy phy={7};struct cfg80211_chan_def out={0};
 expected_phy=&phy;
 assert(rtl8189es_cfg80211_get_channel(&phy,NULL,0,&out)==-ENODATA && !calls);
 assert(rtl8189es_cfg80211_get_channel(&phy,&empty,0,&out)==-ENODATA && !calls);
 assert(rtl8189es_cfg80211_get_channel(&phy,&dev,1,&out)==-ENODATA && !calls);
 assert(rtl8189es_cfg80211_get_channel(&phy,&dev,0xffffffffU,&out)==-ENODATA && !calls);
 for(expected_ht=0;expected_ht<2;expected_ht++) {
  a.mlmepriv.htpriv.ht_option=expected_ht;
  assert(!rtl8189es_cfg80211_get_channel(&phy,&dev,0,&out) && out.marker==99);
 }
 fail=1;expected_ht=1;
 assert(rtl8189es_cfg80211_get_channel(&phy,&dev,0,&out)==-ENODATA && calls==3);
 puts("PASS actual channel callback: link/device refusal, native channel state forwarding and error propagation");
}
'''


class ChannelCallback(unittest.TestCase):
    def test_actual_callback_and_link_admission_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index, source in enumerate((body, body.replace('link_id ||', '0 ||', 1))):
                code, binary = root / f'channel{index}.c', root / f'channel{index}'
                code.write_text(MODEL.replace('@@BODY@@', source))
                subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                                '-Wno-unused-parameter', '-fsanitize=address,undefined',
                                str(code), '-o', str(binary)], check=True)
                result = subprocess.run([str(binary)], capture_output=True)
                if index:
                    self.assertNotEqual(result.returncode, 0)
                else:
                    self.assertEqual(result.returncode, 0, result.stderr.decode())
                    print(result.stdout.decode().strip())


if __name__ == '__main__':
    unittest.main()
