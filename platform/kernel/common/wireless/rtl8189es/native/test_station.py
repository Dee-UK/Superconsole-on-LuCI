#!/usr/bin/env python3
"""Exercise real get/dump station callbacks and rate accounting across packet states."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import runpy
function = runpy.run_path(str(Path(__file__).with_name('test_lifecycle.py')))['function']

PREAMBLE=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint64_t u64;typedef int _irqL;
#define BIT_ULL(n) (1ULL<<(n))
#define KERNEL_VERSION(a,b,c) (((a)<<16)|((b)<<8)|(c))
#define LINUX_VERSION_CODE KERNEL_VERSION(6,18,44)
#define CHANNEL_WIDTH_20 0
#define CHANNEL_WIDTH_40 1
#define RATE_INFO_BW_20 0
#define RATE_INFO_BW_40 1
#define RATE_INFO_FLAGS_MCS 1
#define RATE_INFO_FLAGS_SHORT_GI 4
#define NL80211_STA_INFO_TX_BITRATE 1
#define NL80211_STA_INFO_RX_BITRATE 2
#define NL80211_STA_INFO_TX_BYTES64 3
#define NL80211_STA_INFO_RX_BYTES64 4
#define NL80211_STA_INFO_TX_PACKETS 5
#define NL80211_STA_INFO_RX_PACKETS 6
#define NL80211_STA_INFO_TX_FAILED 7
#define NL80211_STA_INFO_TX_RETRIES 8
#define STATION_INFO_SIGNAL BIT_ULL(9)
#define STATION_INFO_INACTIVE_TIME BIT_ULL(10)
#define STATION_INFO_RX_PACKETS BIT_ULL(NL80211_STA_INFO_RX_PACKETS)
#define STATION_INFO_TX_PACKETS BIT_ULL(NL80211_STA_INFO_TX_PACKETS)
#define STATION_INFO_TX_FAILED BIT_ULL(NL80211_STA_INFO_TX_FAILED)
#define STATION_INFO_TX_BITRATE BIT_ULL(NL80211_STA_INFO_TX_BITRATE)
#define WIFI_STATION_STATE 1
#define _FW_LINKED 2
#define _FALSE 0
#define _TRUE 1
#define ETH_ALEN 6
#define ENOENT 2
#define RTW_INFO(...) ((void)0)
#define MLME_IS_MESH(a) 0
#define _rtw_memcmp(a,b,n) (!memcmp(a,b,n))
#define _rtw_memcpy memcpy
#define _enter_critical_bh(a,b) ((void)(a),(void)(b))
#define _exit_critical_bh(a,b) ((void)(a),(void)(b))
struct rate_info {u16 flags,legacy;u8 mcs,nss,bw;};
struct station_info {u64 filled,tx_bytes,rx_bytes;uint32_t tx_packets,rx_packets,tx_failed,tx_retries,inactive_time;int signal;struct rate_info txrate,rxrate;};
struct sta_info {struct {u8 bw_mode,mac_addr[6];struct {int rssi;}rssi_stat;}cmn;
 struct {u64 tx_bytes,rx_bytes,tx_pkts,rx_data_pkts;uint32_t tx_fail_cnt,tx_retry_cnt,last_rx_time;}sta_stats;
 u8 curr_rx_rate,rtl8189es_rx_rate,rtl8189es_rx_bw,rtl8189es_rx_sgi,rtl8189es_rx_valid,tx_decision,tx_sgi;};
struct wlan_network {struct {u8 MacAddress[6];}network;};
struct mlme_priv {struct wlan_network cur_network;};
struct sta_priv {int asoc_list_lock;struct sta_info *peer;};
typedef struct {struct {u8 cur_bwmode;}mlmeextpriv;struct mlme_priv mlmepriv;struct sta_priv stapriv;struct {int signal_strength;}recvpriv;int factory_marker;} _adapter;
struct net_device {_adapter *adapter;};struct wiphy {int unused;};
#define rtw_netdev_priv(n) ((n)->adapter)
#define sta_rx_data_pkts(s) ((s)->sta_stats.rx_data_pkts)
static u8 rtw_get_current_tx_rate(_adapter *a,struct sta_info *s){(void)a;return s->tx_decision;}
static u8 rtw_get_current_tx_sgi(_adapter *a,struct sta_info *s){(void)a;return s->tx_sgi;}
static int check_fwstate(struct mlme_priv *p,int v){(void)p;(void)v;return 0;}
static int translate_percentage_to_dbm(int n){return n-100;}
static uint32_t rtw_get_passing_time_ms(uint32_t n){return 500-n;}
static int rtw_get_cur_max_rate(_adapter *a){(void)a;return 540;}
static struct sta_info *rtw_get_stainfo(struct sta_priv *p,const u8 *mac){return !memcmp(p->peer->cmn.mac_addr,mac,6)?p->peer:NULL;}
static struct sta_info *rtw_sta_info_get_by_idx(struct sta_priv *p,int idx,u8 *n){*n=1;return idx==0?p->peer:NULL;}
'''
SCENARIO=r'''
int main(void){
 struct sta_info sta={.cmn={.bw_mode=CHANNEL_WIDTH_40,.mac_addr={2,1,2,3,4,5},.rssi_stat={40}}};
 _adapter adapter={.mlmeextpriv={CHANNEL_WIDTH_20},.stapriv={.peer=&sta},.factory_marker=1234};struct net_device net={&adapter};struct wiphy phy={0};u8 mac[6];struct station_info get={0},dump={0};
 assert(!cfg80211_rtw_get_station(&phy,&net,sta.cmn.mac_addr,&get));assert(!(get.filled&BIT_ULL(NL80211_STA_INFO_RX_BITRATE)));assert(!(get.filled&BIT_ULL(NL80211_STA_INFO_TX_BITRATE)));
 for(int mode=0;mode<4;mode++){
  sta.sta_stats.tx_bytes+=5000000000ULL;sta.sta_stats.rx_bytes+=6000000000ULL;sta.sta_stats.tx_pkts+=100;sta.sta_stats.rx_data_pkts+=90;sta.sta_stats.tx_fail_cnt=3;sta.sta_stats.tx_retry_cnt=8;
  sta.tx_decision=mode==0?11:19;sta.tx_sgi=mode>0;adapter.mlmeextpriv.cur_bwmode=mode==2?CHANNEL_WIDTH_40:CHANNEL_WIDTH_20;
  rtl8189es_record_rx_rate(&sta,mode==0?8:19,adapter.mlmeextpriv.cur_bwmode,mode>0);
  sta.curr_rx_rate=31; /* Legacy debug field can change on a bad frame. */
  if(mode==3){sta.tx_decision=31;rtl8189es_record_rx_rate(&sta,31,3,1);}
  memset(&get,0,sizeof(get));memset(&dump,0,sizeof(dump));memset(mac,0,sizeof(mac));
  assert(!cfg80211_rtw_get_station(&phy,&net,sta.cmn.mac_addr,&get));assert(!cfg80211_rtw_dump_station(&phy,&net,0,mac,&dump));assert(!memcmp(mac,sta.cmn.mac_addr,6));
  assert(!memcmp(&get.txrate,&dump.txrate,sizeof(get.txrate)));assert(!memcmp(&get.rxrate,&dump.rxrate,sizeof(get.rxrate)));
  assert(get.tx_bytes==sta.sta_stats.tx_bytes&&dump.rx_bytes==sta.sta_stats.rx_bytes);assert(get.tx_retries==8&&dump.tx_failed==3);assert(get.signal==-60&&dump.signal==-60);
  if(mode==0){assert(get.txrate.legacy==540&&get.rxrate.legacy==240);assert(!get.txrate.flags);}
  else if(mode<3){assert(get.txrate.mcs==7&&get.rxrate.mcs==7&&get.txrate.nss==1);assert(get.txrate.flags&(RATE_INFO_FLAGS_SHORT_GI));assert(get.txrate.bw==(mode==2?RATE_INFO_BW_40:RATE_INFO_BW_20));}
  else {assert(!(get.filled&BIT_ULL(NL80211_STA_INFO_RX_BITRATE)));assert(!(get.filled&BIT_ULL(NL80211_STA_INFO_TX_BITRATE)));}
  assert(adapter.factory_marker==1234);
 }
 assert(cfg80211_rtw_dump_station(&phy,&net,1,mac,&dump)==-ENOENT);
 struct rate_info rate;for(int i=0;i<20;i++){assert(rtl8189es_rate_info(&rate,i,0,0));assert(i<12?rate.legacy>0:rate.mcs==i-12);}
 puts("PASS actual get/dump callbacks, legacy/HT20/HT40/SGI, unavailable rates,64bit counters and packet-state transitions");
}
'''

def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--no-sanitize',action='store_true');a=p.parse_args();header=Path(__file__).with_name('rtl8189es_station.h');source=a.source.read_text();body='\n'.join(function(source,n)for n in ['cfg80211_rtw_get_station','cfg80211_rtw_dump_station'])
    with tempfile.TemporaryDirectory()as t:
        c=Path(t)/'station.c';exe=Path(t)/'station';c.write_text(PREAMBLE+header.read_text()+body+SCENARIO)
        subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-unused-parameter',*([] if a.no_sanitize else ['-fsanitize=address,undefined']),str(c),'-o',str(exe)],check=True);subprocess.run([str(exe)],check=True)
    a.out.write_text(json.dumps({'sanitizers': not a.no_sanitize,'status':'ACTUAL_STATION_GET_DUMP_STATEFUL_REGRESSION_PASS','header_sha256':hashlib.sha256(header.read_bytes()).hexdigest(),'driver_source_sha256':hashlib.sha256(a.source.read_bytes()).hexdigest(),'kernel_and_HAL_boundary_simulated':True,'physical_telemetry_pending':True},indent=2)+'\n')

if __name__=='__main__':main()
