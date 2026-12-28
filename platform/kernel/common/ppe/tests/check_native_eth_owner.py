#!/usr/bin/env python3
"""Execute the common Ethernet manager with explicit FT/engine/notifier models.

Actual FT draining, engine and register logic are qualified separately. This
tests manager ownership, registration unwind, revocation and cached diagnostics;
it does not model actual notifier scheduling, lockdep or physical acceleration.
"""
from pathlib import Path
import subprocess
import tempfile

BASE = Path(__file__).resolve().parents[1]
MODEL = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint32_t u32;typedef uint64_t u64;typedef u64 dma_addr_t;
#define __iomem
#define GFP_KERNEL 0
#define NETIF_F_HW_TC 1
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x)=(v))
#define WARN_ON_ONCE(v) ((v)?(assert(!(v)),true):false)
#define dev_warn_ratelimited(...) ((void)0)
#define container_of(p,t,m) ((t*)((char*)(p)-offsetof(t,m)))
enum tc_setup_type {TC_SETUP_FT,TC_SETUP_BLOCK};
enum {NOTIFY_DONE,NOTIFY_OK,NOTIFY_BAD,NETDEV_REGISTER,NETDEV_CHANGEUPPER,NETDEV_CHANGELOWERSTATE,NETDEV_GOING_DOWN,NETDEV_DOWN,NETDEV_UNREGISTER,NETDEV_CHANGE,NETDEV_PRECHANGEMTU,NETDEV_CHANGEMTU,NETDEV_PRE_CHANGEADDR,NETDEV_CHANGEADDR,NETDEV_FEAT_CHANGE,PM_SUSPEND_PREPARE,PM_HIBERNATION_PREPARE,PM_RESTORE_PREPARE,PM_POST_SUSPEND,PM_POST_HIBERNATION,PM_POST_RESTORE};
struct module {int unused;};struct device_driver{struct module *owner;};struct device{struct device_driver *driver;};struct regmap{int unused;};
struct net_device{bool ethernet,modem;unsigned refs;u64 features;};struct in_device{struct net_device *dev;};struct in_ifaddr{struct in_device *ifa_dev;};
struct flow_cls_offload;struct flow_stats;struct net;
struct mtk_ppe_mdma_endpoint{int ntype,channel,channel_count,rx_ppe;};
struct mtk_ppe_profile{int unused;};static const struct mtk_ppe_profile mtk_ppe_profile_mt6890={0},mtk_ppe_profile_mt6990={1};
struct notifier_block {int(*notifier_call)(struct notifier_block*,unsigned long,void*);int priority;};
struct mutex{bool held;};static unsigned held_locks;
static void mutex_init(struct mutex *m){m->held=false;}
static void mutex_lock(struct mutex *m){assert(!m->held);m->held=true;held_locks++;}
static void mutex_unlock(struct mutex *m){assert(m->held&&held_locks);m->held=false;held_locks--;}
static unsigned allocations,rcu_depth,endpoint_calls,registered;static int fail_after=-1,fail_register=-1;
static void *kzalloc(size_t n,int flags){(void)flags;if(fail_after==0){fail_after=-1;return NULL;}if(fail_after>0)fail_after--;void *p=calloc(1,n);assert(p);allocations++;return p;}
static void kfree(void *p){if(p){assert(allocations);allocations--;free(p);}}
static void dev_hold(struct net_device *d){d->refs++;}static void dev_put(struct net_device *d){assert(d->refs);d->refs--;}
static void rcu_read_lock(void){rcu_depth++;}static void rcu_read_unlock(void){assert(rcu_depth);rcu_depth--;}
static struct net_device *netdev_notifier_info_to_dev(void *p){return p;}
static int listener_add(struct notifier_block *n){assert(n&&n->notifier_call);if(fail_register==0){fail_register=-1;return -EIO;}if(fail_register>0)fail_register--;registered++;return 0;}
static int listener_remove(struct notifier_block *n){assert(n&&registered&&!held_locks);registered--;return 0;}
#define register_netdevice_notifier listener_add
#define register_inetaddr_notifier listener_add
#define register_pm_notifier listener_add
#define unregister_netdevice_notifier listener_remove
#define unregister_inetaddr_notifier listener_remove
#define unregister_pm_notifier listener_remove
'''
STUBS = r'''
static struct mtk_ppe_med_status med_status={.generation=7,.consumed=123,.ready=true};
bool mtk_ppe_med_ready(void){return med_status.ready;}
void mtk_ppe_med_status(struct mtk_ppe_med_status *s){*s=med_status;}
int mtk_ppe_med_register_notifier(struct notifier_block *n){return listener_add(n);}
int mtk_ppe_med_unregister_notifier(struct notifier_block *n){return listener_remove(n);}
int mtk_ppe_ccmni_endpoint(const struct net_device *d,struct mtk_ppe_mdma_endpoint *e){assert(rcu_depth&&d->refs);endpoint_calls++;if(!d->modem||!med_status.ready)return -ENODEV;*e=(struct mtk_ppe_mdma_endpoint){0,7,32,1};return 0;}
struct mtk_ppe_native_flow{struct mtk_ppe_native_flow_spec spec;};
struct mtk_ppe_native_ft{struct mtk_ppe_native_flow *engine;const struct mtk_ppe_native_ft_ops *ops;void *ctx;bool closed;};
static unsigned revokes,ft_queries;static int baseline_error;static bool engine_enabled=true;static bool fail_free;static struct net_device *retained;
int mtk_ppe_native_flow_create(const struct mtk_ppe_native_flow_spec *s,struct mtk_ppe_native_flow **out){assert(!s->owner&&s->ops&&s->ctx&&s->hardware.ctx);*out=kzalloc(sizeof(**out),0);if(!*out)return -ENOMEM;(*out)->spec=*s;return 0;}
int mtk_ppe_native_flow_free(struct mtk_ppe_native_flow *f){if(fail_free)return -EBUSY;kfree(f);return 0;}
int mtk_ppe_native_ft_create(struct mtk_ppe_native_flow *e,const struct mtk_ppe_native_ft_ops *ops,void *ctx,struct mtk_ppe_native_ft **out){*out=kzalloc(sizeof(**out),0);if(!*out)return -ENOMEM;(*out)->engine=e;(*out)->ops=ops;(*out)->ctx=ctx;return 0;}
int mtk_ppe_native_ft_setup(struct mtk_ppe_native_ft *ft,struct net_device *d,enum tc_setup_type t,void *v){(void)v;return !ft->closed&&t==TC_SETUP_FT&&ft->ops->is_ethernet(ft->ctx,d)?0:-EOPNOTSUPP;}
int mtk_ppe_native_ft_prepare_software(struct mtk_ppe_native_ft *ft){assert(!ft->closed);return baseline_error;}
int mtk_ppe_native_ft_revoke(struct mtk_ppe_native_ft *ft){assert(!ft->closed);revokes++;return 0;}
int mtk_ppe_native_ft_status(struct mtk_ppe_native_ft *ft,const struct net_device *dev,struct mtk_ppe_native_flow_status *s){assert(!ft->closed&&ft->engine);ft_queries++;*s=(struct mtk_ppe_native_flow_status){.related=dev&&dev==retained,.enabled=engine_enabled,.bytes={1234,5678},.packets={12,56},.active={1,1},.slots={2,3},.table_entries=16384,.flow_limit=256,.accepted=2};return 0;}
int mtk_ppe_native_ft_stop(struct mtk_ppe_native_ft *ft){assert(!held_locks);if(ft->closed)return fail_free?-EBUSY:0;ft->closed=true;int ret=mtk_ppe_native_flow_free(ft->engine);if(!ret)ft->engine=NULL;return ret;}
void mtk_ppe_native_ft_put(struct mtk_ppe_native_ft *ft){assert(ft->closed);kfree(ft);}
struct host_context{bool ready;unsigned preflights,routes;};
static int actual_eth(void *ctx,const struct net_device *d){assert(ctx);return d&&d->ethernet?1:0;}
static bool actual_ready(void *ctx){return ((struct host_context*)ctx)->ready;}
static int actual_preflight(void *ctx,const struct net_device *d){assert(d);((struct host_context*)ctx)->preflights++;return 0;}
static int actual_route(void *ctx,const struct net_device *d,bool enable,struct mtk_ppe_eth_route_state *state){assert(d);((struct host_context*)ctx)->routes++;state->active=enable;return 0;}
static const struct mtk_ppe_native_eth_ops actual_ops={actual_eth,actual_ready,actual_preflight,actual_route,NULL};
'''
BODY = r'''
int main(void){
 unsigned cases=0;struct device_driver driver={0};struct device dev={&driver};struct regmap regmap={0};struct host_context ctx={.ready=true};
 struct mtk_ppe_native_eth_spec spec={.dev=&dev,.fe=(void*)1,.fe_bytes=0x10000,.ethsys=&regmap,.soc=MTK_PPE_NATIVE_MT6890,.ops=&actual_ops,.ctx=&ctx};
 struct mtk_ppe_native_eth *host=NULL;struct net_device lan={.ethernet=true,.features=NETIF_F_HW_TC},wan={.modem=true},alien={0};u64 data[MTK_NATIVE_STAT_COUNT];
 driver.owner=(struct module*)1;assert(mtk_ppe_native_eth_create(&spec,&host)==-EOPNOTSUPP&&!host);driver.owner=NULL;cases++;
 spec.soc=99;assert(mtk_ppe_native_eth_create(&spec,&host)==-EOPNOTSUPP&&!host);spec.soc=MTK_PPE_NATIVE_MT6890;cases++;
 for(int n=0;n<3;n++){fail_after=n;assert(mtk_ppe_native_eth_create(&spec,&host)==-ENOMEM&&!host&&!allocations&&!registered);cases++;}
 for(int n=0;n<4;n++){fail_register=n;assert(mtk_ppe_native_eth_create(&spec,&host)==-EIO&&!host&&!allocations&&!registered);cases++;}
 for(unsigned soc=0;soc<2;soc++){
  spec.soc=soc;assert(!mtk_ppe_native_eth_create(&spec,&host)&&host&&registered==4&&allocations==3);cases++;
  assert(host->ft->engine->spec.hardware.profile==(soc?&mtk_ppe_profile_mt6990:&mtk_ppe_profile_mt6890));cases++;
  assert(!mtk_ppe_native_eth_setup(host,&lan,TC_SETUP_FT,NULL)&&mtk_ppe_native_eth_setup(host,&alien,TC_SETUP_FT,NULL)==-EOPNOTSUPP);cases++;
  lan.features=0;assert(mtk_ppe_native_eth_setup(host,&lan,TC_SETUP_FT,NULL)==-EOPNOTSUPP&&native_select_ethernet(host,&lan)==-EOPNOTSUPP&&!ctx.preflights);lan.features=NETIF_F_HW_TC;cases++;
  assert(!native_select_ethernet(host,&lan)&&ctx.preflights==1);assert(!native_route_ethernet(host,true)&&host->route.active);cases++;
  assert(native_select_ethernet(host,NULL)==-EBUSY);assert(!native_route_ethernet(host,false)&&!host->route.active);assert(!native_select_ethernet(host,NULL));cases++;
  assert(native_host_ready(host));med_status.ready=false;assert(!native_host_ready(host));med_status.ready=true;ctx.ready=false;assert(!native_host_ready(host));ctx.ready=true;cases++;
  unsigned before=revokes;retained=&wan;wan.modem=false;
  assert(native_netdev_event(&host->netdev,NETDEV_UNREGISTER,&wan)==NOTIFY_DONE&&revokes==before+1);wan.modem=true;retained=NULL;cases++;
  before=revokes;assert(native_netdev_event(&host->netdev,NETDEV_FEAT_CHANGE,&lan)==NOTIFY_DONE&&revokes==before+1);cases++;
  before=revokes;native_netdev_event(&host->netdev,NETDEV_CHANGE,&alien);assert(revokes==before&&!alien.refs);cases++;
  struct in_device idev={&wan};struct in_ifaddr address={&idev};before=revokes;native_inetaddr_event(&host->inetaddr,0,&address);assert(revokes==before+1&&!wan.refs);cases++;
  before=revokes;native_med_event(&host->med,MTK_PPE_MED_STOP,NULL);assert(revokes==before+1);cases++;
  before=revokes;assert(native_pm_event(&host->pm,PM_SUSPEND_PREPARE,NULL)==NOTIFY_OK&&revokes==before+1);cases++;
  assert(!native_host_ready(host));
  assert(native_pm_event(&host->pm,PM_POST_SUSPEND,NULL)==NOTIFY_OK&&native_host_ready(host));cases++;
  mtk_ppe_native_eth_stats(host,data);assert(data[MTK_NATIVE_PRESENT]&&data[MTK_NATIVE_READY]&&data[MTK_NATIVE_BYTES_UP]==1234&&data[MTK_NATIVE_BYTES_DOWN]==5678&&data[MTK_NATIVE_ACTIVE_UP]==1&&data[MTK_NATIVE_SLOTS_DOWN]==3&&data[MTK_NATIVE_MED_CONSUMED]==123&&data[MTK_NATIVE_MED_GENERATION]==7);cases++;
  assert(!mtk_ppe_native_eth_stop(host)&&host->closed&&!registered);cases++;
  before=ft_queries;mtk_ppe_native_eth_stats(host,data);assert(data[MTK_NATIVE_PRESENT]&&!data[MTK_NATIVE_READY]&&!data[MTK_NATIVE_ENABLED]&&ft_queries==before);cases++;
  assert(mtk_ppe_native_eth_revoke(host)==-ENODEV&&!mtk_ppe_native_eth_stop(host));mtk_ppe_native_eth_put(host);host=NULL;ctx.preflights=0;assert(!allocations);cases++;
 }
 spec.software_transport=true;
 assert(!mtk_ppe_native_eth_create(&spec,&host)&&host->paused&&!native_host_ready(host));cases++;
 engine_enabled=false;baseline_error=-EIO;
 assert(mtk_ppe_native_eth_resume(host)==-EIO);mtk_ppe_native_eth_stats(host,data);assert(!data[MTK_NATIVE_READY]);cases++;
 baseline_error=0;engine_enabled=true;
 assert(!mtk_ppe_native_eth_resume(host)&&!host->paused&&native_host_ready(host));cases++;
 assert(!mtk_ppe_native_eth_pause(host)&&host->paused&&!native_host_ready(host));cases++;
 ctx.ready=false;assert(native_pm_event(&host->pm,PM_POST_SUSPEND,NULL)==NOTIFY_DONE&&host->paused);cases++;
 ctx.ready=true;
 mtk_ppe_native_eth_stats(host,data);assert(!data[MTK_NATIVE_READY]);cases++;
 assert(!mtk_ppe_native_eth_resume(host)&&native_host_ready(host));cases++;
 assert(!mtk_ppe_native_eth_stop(host));mtk_ppe_native_eth_put(host);host=NULL;cases++;
 memset(data,0xff,sizeof(data));mtk_ppe_native_eth_stats(NULL,data);for(unsigned i=0;i<MTK_NATIVE_STAT_COUNT;i++)assert(!data[i]);cases++;
 assert(!held_locks&&!registered&&!allocations&&!rcu_depth&&!lan.refs&&!wan.refs);printf("PASS: %u actual native Ethernet manager scenarios; registration unwind, withdrawal/revocation, cached diagnostics and stop/put; explicit boundary models, no hardware\n",cases);
}
'''


def owned(name):
    return '\n'.join(line for line in (BASE / name).read_text().splitlines()
                     if not line.startswith('#include')) + '\n'


def main():
    source = MODEL + owned('host/mtk_ppe_native_eth.h') + owned('core/mtk_ppe_native_hw.h') + owned('core/mtk_ppe_native_flow.h') + owned('core/mtk_ppe_native_ft.h') + owned('mdma/mtk_ppe_med.h') + STUBS + owned('host/mtk_ppe_native_eth.c') + BODY
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        src = root / 'owner.c'
        exe = root / 'owner'
        flags = ['-std=gnu11', '-Wall', '-Wextra', '-Werror', '-Wno-unused-function', '-fsanitize=address,undefined', '-fno-sanitize-recover=all', '-g']
        src.write_text(source)
        subprocess.run(['cc', *flags, str(src), '-o', str(exe)], check=True)
        subprocess.run([str(exe)], check=True)
        for label, before, after in [
                ('withdrawn-endpoint-identity', '!mtk_ppe_native_ft_status(host->ft, dev, &status) && status.related', 'false'),
                ('hardware-tc-admission', 'return dev && (dev->features & NETIF_F_HW_TC) &&', 'return dev &&'),
                ('listener-drain-lock', 'mutex_unlock(&host->lifecycle);\n /* Do not hold', '/* omitted unlock */\n /* Do not hold')]:
            if source.count(before) != 1:
                raise ValueError('native host mutation context differs: ' + label)
            src.write_text(source.replace(before, after, 1))
            subprocess.run(['cc', *flags, '-Wno-unused-variable', str(src), '-o', str(exe)], check=True)
            result = subprocess.run([str(exe)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
            if not result.returncode:
                raise ValueError('native host mutation survived: ' + label)
        print('PASS: lost retained-endpoint identity, hardware-TC bypass and listener-drain lock mutations rejected')


if __name__ == '__main__':
    main()
