"""Actual regulatory adapter at explicit kernel/HAL/command boundaries; no RF."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent
PREAMBLE = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <limits.h>
typedef uint8_t u8; typedef uint32_t u32; typedef int16_t s16; typedef int64_t s64;
#define CONFIG_IOCTL_CFG80211 1
#define NUM_NL80211_BANDS 3
#define IEEE80211_CHAN_DISABLED 1U
#define IEEE80211_CHAN_NO_IR 2U
#define IEEE80211_CHAN_RADAR 4U
#define SCAN_PASSIVE 1
#define SCAN_ACTIVE 0
#define _SUCCESS 1
#define _FAIL 0
#define MBM_PDBM 100
#define UNSPECIFIED_MBM 32767
#define RTW_CMDF_WAIT_ACK 1
#define RTW_WARN(...) ((void)0)
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define READ_ONCE(a) (a)
#define min_t(t,a,b) ((t)(a)<(t)(b)?(t)(a):(t)(b))
struct ieee80211_channel {u32 flags;unsigned hw_value;int max_power;};
struct ieee80211_supported_band {struct ieee80211_channel *channels;unsigned n_channels;};
struct regulatory_request {int initiator;char alpha2[2];};
enum {NL80211_REGDOM_SET_BY_CORE,NL80211_REGDOM_SET_BY_USER,NL80211_REGDOM_SET_BY_COUNTRY_IE};
struct wiphy {struct ieee80211_supported_band *bands[NUM_NL80211_BANDS];u32 regulatory_flags;
 void (*reg_notifier)(struct wiphy*,struct regulatory_request*);};
typedef struct {u8 ChannelNum,ScanType;int preserved;} RT_CHANNEL_INFO;
struct rf_ctl_t {RT_CHANNEL_INFO channel_set[14];u8 max_chan_nums,ChannelPlan;};
struct hal_spec_t {u8 txgi_max,txgi_pdbm;};
struct dvobj_priv;
typedef struct {struct hal_spec_t spec;u8 channel;}_adapter;
struct dvobj_priv {_adapter *primary;struct wiphy *phy;struct rf_ctl_t rf;};
static struct dvobj_priv dv;static struct wiphy phy;static _adapter adapter;
static struct ieee80211_channel channels[4];static struct ieee80211_supported_band band;
static RT_CHANNEL_INFO template_plan[14];static unsigned plan_count,country_calls,fallback_calls;
static int country_ok=1,fallback_ok=1,inject;
#define wiphy_to_dvobj(w) ((void)(w),&dv)
#define dvobj_to_rfctl(d) (&(d)->rf)
#define dvobj_get_primary_adapter(d) ((d)->primary)
#define dvobj_to_wiphy(d) ((d)->phy)
#define GET_HAL_SPEC(a) (&(a)->spec)
static unsigned rtw_ch2freq(unsigned ch){return ch;}
static u8 rtw_get_oper_ch(_adapter *a){return a->channel;}
static struct ieee80211_channel *ieee80211_get_channel(struct wiphy *w,unsigned f){
 for(unsigned b=0;b<NUM_NL80211_BANDS;b++)if(w->bands[b])for(unsigned i=0;i<w->bands[b]->n_channels;i++)
  if(w->bands[b]->channels[i].hw_value==f)return &w->bands[b]->channels[i];return NULL;
}
static u32 model_cmpxchg(u32 *p,u32 old,u32 new){
 if(inject){*p|=1U<<20;inject=0;}u32 prior=*p;if(prior==old)*p=new;return prior;
}
#define cmpxchg(p,a,b) model_cmpxchg((p),(a),(b))
static int rtw_set_country(_adapter*,const char*);
static int rtw_set_chplan_cmd(_adapter*,int,u8,int);
'''
SCENARIO = r'''
static void command_plan(void){
 dv.rf.max_chan_nums=plan_count;memcpy(dv.rf.channel_set,template_plan,sizeof(template_plan));
 rtl8189es_sync_channel_plan(&phy);rtw_regd_apply_flags(&phy);
}
static int rtw_set_country(_adapter *a,const char *s){
 assert(a==&adapter && s);country_calls++;if(!country_ok)return _FAIL;command_plan();return _SUCCESS;
}
static int rtw_set_chplan_cmd(_adapter *a,int flags,u8 plan,int sw){
 assert(a==&adapter && flags==RTW_CMDF_WAIT_ACK && plan==dv.rf.ChannelPlan && !sw);
 fallback_calls++;if(!fallback_ok)return _FAIL;command_plan();return _SUCCESS;
}
static void reset(void){
 memset(&dv,0,sizeof(dv));memset(&phy,0,sizeof(phy));memset(template_plan,0,sizeof(template_plan));
 for(unsigned i=0;i<4;i++)channels[i]=(struct ieee80211_channel){.hw_value=(i+1)*3,.max_power=20};
 band=(struct ieee80211_supported_band){channels,4};phy.bands[0]=&band;phy.regulatory_flags=0xa5;
 adapter=(_adapter){.spec={63,2},.channel=3};dv.primary=&adapter;dv.phy=&phy;dv.rf.ChannelPlan=7;
 plan_count=4;for(unsigned i=0;i<4;i++)template_plan[i]=(RT_CHANNEL_INFO){(i+1)*3,SCAN_ACTIVE,1234};
 dv.rf.max_chan_nums=4;memcpy(dv.rf.channel_set,template_plan,sizeof(template_plan));
 country_calls=fallback_calls=0;country_ok=fallback_ok=1;inject=0;
}
int main(void){
 unsigned cases=0;reset();assert(!rtw_regd_init(&phy) && phy.regulatory_flags==0xa5 && phy.reg_notifier);
 for(unsigned flags=0;flags<256;flags++)for(unsigned state=0;state<3;state++){
  reset();channels[0].flags=flags;if(state==1)dv.rf.channel_set[0].ScanType=SCAN_PASSIVE;
  if(state==2)dv.rf.channel_set[0].ChannelNum=99;
  rtw_regd_apply_flags(&phy);u32 added=state==1?IEEE80211_CHAN_NO_IR:state==2?IEEE80211_CHAN_DISABLED:0;
  assert(channels[0].flags==(flags|added));assert(phy.regulatory_flags==0xa5);cases++;
 }
 reset();channels[0].flags=8;inject=1;rtw_regd_apply_flags(&phy);assert(channels[0].flags==(8|(1U<<20)));cases++;
 reset();channels[1].flags=IEEE80211_CHAN_DISABLED;channels[2].flags=IEEE80211_CHAN_NO_IR;channels[3].max_power=-1;
 rtl8189es_sync_channel_plan(&phy);assert(dv.rf.max_chan_nums==2 && dv.rf.channel_set[0].ChannelNum==3);
 assert(dv.rf.channel_set[1].ChannelNum==9 && dv.rf.channel_set[1].ScanType==SCAN_PASSIVE);
 for(unsigned i=2;i<14;i++)assert(!dv.rf.channel_set[i].ChannelNum);assert(dv.rf.channel_set[0].preserved==1234);cases++;
 reset();dv.rf.max_chan_nums=255;rtl8189es_sync_channel_plan(&phy);assert(!dv.rf.max_chan_nums);rtw_regd_apply_flags(&phy);
 for(unsigned i=0;i<4;i++)assert(channels[i].flags&IEEE80211_CHAN_DISABLED);cases++;
 reset();channels[0].flags=IEEE80211_CHAN_NO_IR;template_plan[0].ScanType=SCAN_PASSIVE;
 struct regulatory_request req={NL80211_REGDOM_SET_BY_USER,{'G','B'}};rtw_reg_notifier(&phy,&req);assert(channels[0].flags&IEEE80211_CHAN_NO_IR);
 /* The native core, not this driver, supplies the next policy's fresh flags. */
 channels[0].flags=0;template_plan[0].ScanType=SCAN_ACTIVE;rtw_reg_notifier(&phy,&req);assert(!channels[0].flags && country_calls==2);cases++;
 reset();country_ok=0;rtw_reg_notifier(&phy,&req);assert(country_calls==1 && fallback_calls==1);cases++;
 reset();country_ok=fallback_ok=0;rtw_reg_notifier(&phy,&req);for(unsigned i=0;i<4;i++)assert((channels[i].flags&3)==3);cases++;
 reset();req.initiator=NL80211_REGDOM_SET_BY_CORE;rtw_reg_notifier(&phy,&req);assert(!country_calls && fallback_calls==1);cases++;
 for(int power=0;power<=60;power++)for(int requested=-1;requested<=3000;requested+=500){
  reset();channels[0].max_power=power;s16 input=requested<0?UNSPECIFIED_MBM:requested;
  int expected=power*100;if(expected>3100)expected=3100;if(input!=UNSPECIFIED_MBM && expected>input)expected=input;
  assert(rtl8189es_native_power_limit(&dv,input)==expected);cases++;
 }
 reset();channels[0].max_power=INT_MAX;assert(rtl8189es_native_power_limit(&dv,UNSPECIFIED_MBM)==3100);cases++;
 channels[0].flags=IEEE80211_CHAN_DISABLED;assert(!rtl8189es_native_power_limit(&dv,UNSPECIFIED_MBM));
 reset();dv.primary=NULL;assert(!rtl8189es_native_power_limit(&dv,UNSPECIFIED_MBM));cases++;
 reset();adapter.spec.txgi_pdbm=0;assert(!rtl8189es_native_power_limit(&dv,UNSPECIFIED_MBM));cases++;
 reset();channels[0].max_power=-1;rtw_regd_apply_flags(&phy);assert((channels[0].flags&3)==3);assert(!rtl8189es_native_power_limit(&dv,UNSPECIFIED_MBM));cases++;
 printf("PASS %u actual native regulatory/power boundary cases; monotonic flags, concurrent core update, plan filtering, country/failure transitions and HAL cap units\n",cases);
}
'''

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--no-sanitize',action='store_true')
    parser.add_argument('--source',type=Path,default=BASE/'regulatory.c');parser.add_argument('--out',type=Path);args=parser.parse_args()
    if args.out and args.out.exists():raise ValueError('regulatory model receipt exists')
    raw=args.source.read_bytes()
    if raw!=(BASE/'regulatory.c').read_bytes():raise ValueError('actual regulatory source differs from owned adapter')
    source='\n'.join(line for line in raw.decode().splitlines() if not line.startswith('#include'))
    with tempfile.TemporaryDirectory() as tmp:
        for i,body in enumerate((source,source.replace('old | limits','limits',1),source.replace('cap = min_t(s64, (s64)ch->max_power * MBM_PDBM, ceiling);','cap = ceiling;',1))):
            code=Path(tmp)/f'regd{i}.c';binary=Path(tmp)/f'regd{i}';code.write_text(PREAMBLE+body+SCENARIO)
            subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-misleading-indentation',* ([] if args.no_sanitize else ['-fsanitize=address,undefined']),str(code),'-o',str(binary)],check=True)
            result=subprocess.run([str(binary)],capture_output=True)
            if i:
                if result.returncode==0:raise ValueError('regulatory/power restriction mutation admitted')
            elif result.returncode:raise ValueError(result.stderr.decode())
            else:print(result.stdout.decode().strip())
    print('PASS native-flag loss and missing native-power cap mutations rejected; sanitizers:',not args.no_sanitize)
    if args.out:args.out.write_text(json.dumps({'version':1,'status':'ACTUAL_NATIVE_REGULATORY_POWER_BOUNDARY_PASS',
        'source-sha256':hashlib.sha256(raw).hexdigest(),'sanitizers':not args.no_sanitize,
        'boundary-cases':1206,'restriction-loss-and-missing-power-cap-mutations-rejected':True,
        'kernel-and-HAL-boundary-simulated':True,'physical-RF-qualified':False},indent=2)+'\n')

if __name__=='__main__':main()
