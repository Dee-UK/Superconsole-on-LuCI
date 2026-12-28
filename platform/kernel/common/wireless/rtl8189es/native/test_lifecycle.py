#!/usr/bin/env python3
"""Replay real driver registration helpers at a simulated cfg80211 boundary.

The notifier boundary models Linux6.18's wdev.registered gate and already-held
wiphy/RTNL locks. This reproduces the live deletion stack before the repair.
Physical hostapd/netifd/client acceptance remains a separate hardware gate.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile


def function(text, name):
    i = text.index(name+'(')
    a = text.rfind('\n', 0, i)+1
    b = text.index('{', i)
    depth = 1
    end = b+1
    while depth:
        depth += (text[end] == '{') - (text[end] == '}')
        end += 1
    return text[a:end]


PREAMBLE = r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define KERNEL_VERSION(a,b,c) (((a)<<16)+((b)<<8)+(c))
#define LINUX_VERSION_CODE KERNEL_VERSION(6,18,44)
typedef unsigned char u8;
#define _SUCCESS 1
#define _FAIL 0
#define DRIVER_DISAPPEAR 9
#define CONFIG_IOCTL_CFG80211
#ifdef REPAIRED
#define RTW_SINGLE_WIPHY
#endif
#define RTW_INFO(...) ((void)0)
#define rtw_warn_on(x) assert(!(x))
static int wiphy_locked, violations, phy_unregisters;
struct net_device { int registered, wdev_registered; unsigned char mac[6]; };
struct dvobj_priv { int callback; };
typedef struct {
 struct net_device *pnetdev; struct dvobj_priv *dvobj;
 int registered, ndev_unregistering, DriverState, iface_id;
 unsigned char mac[6]; int retained_profile;
} _adapter;
#define adapter_to_dvobj(a) ((a)->dvobj)
#define adapter_mac_addr(a) ((a)->mac)
#define adapter_to_wiphy(a) (a)
static u8 rtw_rtnl_lock_needed(struct dvobj_priv *d) {return !d->callback;}
static int rtw_cfg80211_ndev_res_register(_adapter *a) {(void)a;return _SUCCESS;}
static void rtw_cfg80211_ndev_res_unregister(_adapter *a) {(void)a;}
static void rtw_init_netdev_name(struct net_device *d,const char *n) {(void)d;(void)n;}
static void eth_hw_addr_set(struct net_device *d,const unsigned char *m) {memcpy(d->mac,m,6);}
static int register_netdevice(struct net_device *d) {
 if(!d->wdev_registered && wiphy_locked) violations++;
 d->registered=1;d->wdev_registered=1;return 0;
}
static int register_netdev(struct net_device *d) {assert(!wiphy_locked);return register_netdevice(d);}
static int cfg80211_register_netdevice(struct net_device *d) {
 assert(wiphy_locked);d->wdev_registered=1;return register_netdevice(d);
}
static void unregister_netdevice(struct net_device *d) {
 if(d->wdev_registered && wiphy_locked) violations++;
 d->wdev_registered=0;d->registered=0;
}
static void unregister_netdev(struct net_device *d) {assert(!wiphy_locked);unregister_netdevice(d);}
static void cfg80211_unregister_netdevice(struct net_device *d) {
 assert(wiphy_locked);d->wdev_registered=0;unregister_netdevice(d);
}
static void rtw_wiphy_unregister(_adapter *a) {(void)a;phy_unregisters++;if(wiphy_locked)violations++;}
'''

SCENARIO = r'''
int main(void) {
 struct dvobj_priv d={0};struct net_device n[2]={{0},{0}};
 _adapter a[2]={{0},{0}};int i;
 for(i=0;i<2;i++) {
  a[i].dvobj=&d;a[i].pnetdev=&n[i];a[i].retained_profile=1234;
  memcpy(a[i].mac,"\002\021\042\063\104\125",6);
  assert(rtw_os_ndev_register(&a[i],"wlan")==_SUCCESS);
 }
 /* netifd removes initial interfaces in cfg80211 callbacks, then recreates AP. */
 d.callback=1;wiphy_locked=1;
 for(i=0;i<2;i++)rtw_os_ndev_unregister(&a[i]);
 for(i=0;i<3;i++) {
  assert(rtw_os_ndev_register(&a[0],"phy0-ap0")==_SUCCESS);
  assert(a[0].registered && n[0].registered && a[0].retained_profile==1234);
  assert(!memcmp(n[0].mac,a[0].mac,6));
  rtw_os_ndev_unregister(&a[0]);assert(!a[0].registered);
 }
#ifdef REPAIRED
 assert(!violations && !phy_unregisters);
#else
 assert(violations>0 && phy_unregisters>0);
#endif
 /* Independent device removal remains usable outside a cfg80211 callback. */
 wiphy_locked=0;d.callback=0;
 assert(rtw_os_ndev_register(&a[0],"wlan")==_SUCCESS);
 rtw_os_ndev_unregister(&a[0]);
 puts("PASS real registration helpers across removal/recreation/MAC/profile and device removal");
}
'''


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--before', type=Path, required=True)
    p.add_argument('--after', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--no-sanitize', action='store_true')
    a = p.parse_args()
    hashes = {}
    with tempfile.TemporaryDirectory() as tmp:
        for name, source in [('before', a.before), ('after', a.after)]:
            raw = source.read_text()
            body = '\n'.join(function(raw, n) for n in
                             ['rtw_os_ndev_register', 'rtw_os_ndev_unregister'])
            f = Path(tmp)/(name+'.c')
            f.write_text(PREAMBLE+body+SCENARIO)
            exe = Path(tmp)/name
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                            '-Wno-unused-function', *([] if a.no_sanitize else ['-fsanitize=address,undefined']),
                            *(['-DREPAIRED'] if name == 'after' else []), str(f), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True)
            hashes[name] = hashlib.sha256(source.read_bytes()).hexdigest()
    a.out.write_text(json.dumps({'sanitizers': not a.no_sanitize,'status': 'REAL_DRIVER_CFG80211_LIFECYCLE_REGRESSION_PASS',
                                'sources': hashes, 'old_notifier_lock_fault_reproduced': True,
                                'repaired_stateful_recreate_and_identity_pass': True,
                                'kernel_notifier_boundary_simulated': True,
                                'physical_AP_qualified': False}, indent=2)+'\n')


if __name__ == '__main__':
    main()
