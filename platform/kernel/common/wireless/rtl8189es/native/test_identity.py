#!/usr/bin/env python3
"""Replay actual VIF identity and radio-registration C at kernel/HAL boundaries."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import runpy
function = runpy.run_path(str(Path(__file__).with_name('test_lifecycle.py')))['function']

PREAMBLE = r'''
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#define RTW_SINGLE_WIPHY
#define CONFIG_80211N_HT
#define CONFIG_IEEE80211_BAND_5GHZ 0
#define NL80211_BAND_2GHZ 0
#define BAND_ON_2_4G 0
#define ETH_ALEN 6
#define _FAIL 0
#define _SUCCESS 1
#define RTW_INFO(...) ((void)0)
#define _rtw_memcpy memcpy
#define GET_HAL_RFPATH(a) 1
#define IsSupported24G(m) ((m)==1)
typedef unsigned char u8;
struct ieee80211_supported_band { struct {int supported;} ht_cap; };
struct wiphy {struct ieee80211_supported_band *bands[1]; unsigned char perm_addr[6];};
struct wireless_dev {struct wiphy *wiphy;};
struct dvobj_priv;
typedef struct {struct {int wireless_mode;} registrypriv; struct wireless_dev *rtw_wdev;
 unsigned char mac[6];struct dvobj_priv *dvobj;} _adapter;
struct dvobj_priv {_adapter *primary;struct wiphy *wiphy;};
struct vif_params {unsigned char macaddr[6];};
#define adapter_mac_addr(a) ((a)->mac)
#define adapter_to_dvobj(a) ((a)->dvobj)
#define dvobj_get_primary_adapter(d) ((d)->primary)
#define dvobj_to_wiphy(d) ((d)->wiphy)
static int is_valid_ether_addr(const unsigned char *m) {
 unsigned n=0;for(int i=0;i<6;i++)n|=m[i];return n && !(m[0]&1);
}
static int is_zero_ether_addr(const unsigned char *m) {unsigned n=0;for(int i=0;i<6;i++)n|=m[i];return !n;}
static int ht_calls, registered;
static void rtw_cfg80211_init_ht_capab(_adapter *a,void *cap,int b,int rf) {
 (void)a;(void)b;assert(rf==1);ht_calls++;((struct ieee80211_supported_band *)cap)->ht_cap.supported=1;
}
static int wiphy_register(struct wiphy *p) {
 assert(p->bands[0]->ht_cap.supported);assert(is_valid_ether_addr(p->perm_addr));registered++;return 0;
}
#define rtw_wiphy_register wiphy_register
'''
SCENARIO = r'''
int main(void) {
 struct ieee80211_supported_band band={0};struct wiphy phy={.bands={&band}};
 struct wireless_dev wdev={&phy};struct dvobj_priv d={0};
 _adapter primary={.registrypriv={1},.rtw_wdev=&wdev,.mac={2,1,2,3,4,5},.dvobj=&d};
 _adapter secondary={.registrypriv={1},.rtw_wdev=&wdev,.mac={2,1,2,3,6,5},.dvobj=&d};
 unsigned char requested[6]={2,9,8,7,6,5},invalid[6]={1,2,3,4,5,6},zero[6]={0};
 struct vif_params params;memcpy(params.macaddr,requested,6);d.primary=&primary;d.wiphy=&phy;
 assert(rtw_cfg80211_dev_res_register(&d)==_SUCCESS);assert(registered==1 && ht_calls==1);
 assert(!memcmp(phy.perm_addr,primary.mac,6));
 for(int i=0;i<4;i++) {
  assert(!rtl8189es_cfg80211_vif_mac(&secondary,&params));assert(!memcmp(secondary.mac,requested,6));
  rtw_cfg80211_init_wiphy(&secondary);assert(!memcmp(phy.perm_addr,primary.mac,6));
 }
 memcpy(params.macaddr,invalid,6);assert(rtl8189es_cfg80211_vif_mac(&secondary,&params)==-EINVAL);
 assert(!memcmp(secondary.mac,requested,6));memcpy(params.macaddr,zero,6);
 assert(!rtl8189es_cfg80211_vif_mac(&secondary,&params));assert(!memcmp(secondary.mac,requested,6));
 assert(!rtl8189es_cfg80211_vif_mac(&secondary,&params));
 assert(!rtl8189es_cfg80211_vif_mac(&secondary,NULL));assert(!memcmp(secondary.mac,requested,6));
 puts("PASS actual VIF MAC requests/refusals, physical identity and capabilities before registration");
}
'''


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--no-sanitize', action='store_true')
    a=p.parse_args()
    text=a.source.read_text()
    body='\n'.join(function(text,n)for n in ['rtl8189es_cfg80211_vif_mac','rtw_cfg80211_init_wiphy','rtw_cfg80211_dev_res_register'])
    with tempfile.TemporaryDirectory()as tmp:
        source=Path(tmp)/'identity.c';exe=Path(tmp)/'identity'
        source.write_text(PREAMBLE+body+SCENARIO)
        subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror',*([] if a.no_sanitize else ['-fsanitize=address,undefined']),str(source),'-o',str(exe)],check=True)
        subprocess.run([str(exe)],check=True)
    a.out.write_text(json.dumps({'sanitizers': not a.no_sanitize,'status':'REAL_DRIVER_IDENTITY_REGISTRATION_REGRESSION_PASS',
       'source_sha256':hashlib.sha256(a.source.read_bytes()).hexdigest(),
       'actual_C_helpers_exercised':True,'kernel_and_HAL_boundary_simulated':True,
       'physical_acceptance_pending':True},indent=2)+'\n')


if __name__=='__main__':main()
