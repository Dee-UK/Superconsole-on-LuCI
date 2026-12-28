#!/usr/bin/env python3
"""Run actual common resource manager with sanitizer-backed kernel primitive models.

These tests verify owned logic and real pthread removal interleavings, not native
kernel lockdep, a real DMA owner, flow programming or hardware qualification.
"""
import ast
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

BASE=Path(__file__).resolve().parents[1]
model=ast.parse((BASE/'tests/check_mdma_path.py').read_text())
declarations=next(ast.literal_eval(n.value) for n in model.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='declarations' for t in n.targets))
def owned(path):
    return re.sub(r'^#include .*\n','',path.read_text(),flags=re.M)
code=r'''
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdatomic.h>
#include <unistd.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint16_t __be16;
struct net_device;
''' + declarations + r'''
struct net_device_ops {int (*ndo_fill_forward_path)(struct net_device_path_ctx *,struct net_device_path *);};
struct net_device {const struct net_device_ops *netdev_ops;int reg_state;unsigned refs;int channel,count,callback_error;bool retain_ctx,wrong_dev;int ifindex;void *namespace;};
struct device {unsigned refs;};struct module {unsigned refs;bool going;};
struct notifier_block {int (*notifier_call)(struct notifier_block *,unsigned long,void *);};
#define NETREG_REGISTERED 1
#define NETDEV_UNREGISTER 10
#define NOTIFY_DONE 0
#define GFP_KERNEL 0
struct mutex {pthread_mutex_t value;};
#define mutex_init(m) pthread_mutex_init(&(m)->value,NULL)
#define DEFINE_MUTEX(name) struct mutex name={.value=PTHREAD_MUTEX_INITIALIZER}
static void mutex_lock(struct mutex *m){pthread_mutex_lock(&m->value);}
static void mutex_unlock(struct mutex *m){pthread_mutex_unlock(&m->value);}
#define READ_ONCE(x) __atomic_load_n(&(x),__ATOMIC_ACQUIRE)
#define smp_load_acquire(p) __atomic_load_n((p),__ATOMIC_ACQUIRE)
#define smp_store_release(p,v) __atomic_store_n((p),(v),__ATOMIC_RELEASE)
#define IS_ENABLED(x) (x)
static int CONFIG_HW_NAT,CONFIG_NETFILTER_XT_TARGET_FLOWOFFLOAD;
static bool fail_alloc;
static atomic_uint allocations;static unsigned device_holds,device_puts;
static void *kzalloc(size_t n,int flags){(void)flags;if(fail_alloc){fail_alloc=false;return NULL;}void *p=calloc(1,n);assert(p);allocations++;return p;}
static void kfree(void *p){if(p)allocations--;free(p);}
static void get_device(struct device *d){d->refs++;}
static void put_device(struct device *d){assert(d->refs);d->refs--;}
static bool try_module_get(struct module *m){if(!m)return true;if(m->going)return false;m->refs++;return true;}
static void module_put(struct module *m){if(m){assert(m->refs);m->refs--;}}
static struct net_device *indexed_dev;
static void *dev_net(const struct net_device *d){return d->namespace;}
static struct net_device *dev_get_by_index(void *net,int index){
 if(!indexed_dev||indexed_dev->namespace!=net||indexed_dev->ifindex!=index||indexed_dev->reg_state!=NETREG_REGISTERED)return NULL;
 indexed_dev->refs++;device_holds++;return indexed_dev;
}
static void dev_put(struct net_device *d){assert(d->refs);d->refs--;device_puts++;}
typedef struct {pthread_mutex_t mutex;pthread_cond_t cond;} wait_queue_head_t;
#define init_waitqueue_head(w) do {assert(!pthread_mutex_init(&(w)->mutex,NULL));assert(!pthread_cond_init(&(w)->cond,NULL));} while(0)
#define wait_event(w,predicate) do {pthread_mutex_lock(&(w).mutex);while(!(predicate))pthread_cond_wait(&(w).cond,&(w).mutex);pthread_mutex_unlock(&(w).mutex);} while(0)
static void wake_up_all(wait_queue_head_t *w){pthread_mutex_lock(&w->mutex);pthread_cond_broadcast(&w->cond);pthread_mutex_unlock(&w->mutex);}
static bool rtnl_held=true;
static unsigned rcu_depth;
#define ASSERT_RTNL() assert(rtnl_held)
static void rcu_read_lock(void){rcu_depth++;}
static void rcu_read_unlock(void){assert(rcu_depth);rcu_depth--;}
#define EXPORT_SYMBOL_GPL(x)
#define __init
#define __exit
#define MODULE_DESCRIPTION(x)
#define MODULE_LICENSE(x)
#define module_init(fn) static const unsigned init_phase=6;static int (* const initref)(void) __attribute__((used))=fn
#define subsys_initcall_sync(fn) static const unsigned init_phase=45;static int (* const initref)(void) __attribute__((used))=fn
#define module_exit(fn) static void (* const exitref)(void) __attribute__((used))=fn
static struct notifier_block *registered_notifier;
static bool fail_notifier;
static int register_netdevice_notifier(struct notifier_block *n){assert(!registered_notifier);if(fail_notifier)return -ENOMEM;registered_notifier=n;return 0;}
static void unregister_netdevice_notifier(struct notifier_block *n){assert(registered_notifier==n);registered_notifier=NULL;}
static const struct net_device *netdev_notifier_info_to_dev(void *p){return p;}
''' + owned(BASE/'ccmni/mtk_ppe_mdma_path.h') + owned(BASE/'core/mtk_ppe_resources.h') + owned(BASE/'core/mtk_ppe_resources.c') + r'''
static unsigned cases,ownership_calls;static atomic_uint flushes,quiesces;
static atomic_bool quiesce_gate,quiesce_entered,quiesce_continue,notifier_done;
static bool own=true;
static struct mtk_ppe_resource_spec spec;
static struct net_device foreign;
static int callback(struct net_device_path_ctx *ctx,struct net_device_path *p){
 const struct net_device *d=ctx->dev;
 if(!rtnl_held)assert(rcu_depth==1);
 if(d->callback_error)return d->callback_error;
 struct mtk_ppe_mdma_endpoint ep={0,d->channel,d->count,1};
 int ret=mtk_ppe_mdma_path_fill(ctx,p,&ep);
 if(d->retain_ctx)ctx->dev=d;if(d->wrong_dev)p->dev=&foreign;return ret;
}
static const struct net_device_ops netops={callback};
static bool owns(void *ctx,const struct net_device *dev,const struct net_device_path *path){assert(ctx==&own);assert(dev==path->dev);ownership_calls++;return own;}
static void flush(void *ctx,const struct net_device *dev){assert(ctx==&own&&dev);flushes++;}
static void quiesce(void *ctx){
 assert(ctx==&own);quiesces++;
 if(atomic_load(&quiesce_gate)){atomic_store(&quiesce_entered,true);while(!atomic_load(&quiesce_continue))sched_yield();}
 struct mtk_ppe_resource_provider *other=NULL;
 assert(mtk_ppe_resources_reserve(&spec,&other)==-EBUSY&&!other);
 assert(resource_provider&&resource_provider->draining);
}
static const struct mtk_ppe_resource_ops ops={owns,flush,quiesce};
static void failure(struct net_device_path *path,int error){
 struct mtk_ppe_resource_lease *l=NULL;unsigned refs=path&&path->dev?path->dev->refs:0;
 assert(mtk_ppe_resources_get(path,&l)==error&&!l);assert(!spec.owner->refs);
 if(path&&path->dev)assert(refs==path->dev->refs);cases++;
}
static atomic_bool removed;
static void *remove_thread(void *p){mtk_ppe_resources_remove(p);atomic_store(&removed,true);return NULL;}
static void *notifier_thread(void *dev){registered_notifier->notifier_call(registered_notifier,NETDEV_UNREGISTER,dev);atomic_store(&notifier_done,true);return NULL;}
static void *quarantine_thread(void *p){return (void *)(intptr_t)mtk_ppe_resources_quarantine(p);}
int main(void){
 struct device parent={0};struct module owner={0};struct mtk_ppe_resource_provider *p=NULL,*other=NULL;
 struct net_device dev={.netdev_ops=&netops,.reg_state=NETREG_REGISTERED,.count=32,.channel=7,.ifindex=5};
 struct net_device_path path={.type=DEV_PATH_MTK_MDMA,.dev=&dev,.mtk_mdma={0,7,1}};
 spec=(struct mtk_ppe_resource_spec){&parent,&owner,&ops,&own};indexed_dev=&dev;
 struct net_device_path_stack stack={.num_paths=1,.path={path}};assert(mtk_ppe_mdma_stack_valid(&stack,2));cases++;
 #ifdef MODULE
 assert(init_phase==6);
 #else
 assert(init_phase==45);
 #endif
 assert(mtk_ppe_resources_reserve(&spec,&p)==-EAGAIN&&!p&&!parent.refs);cases++;
 fail_notifier=true;assert(mtk_ppe_resources_init()==-ENOMEM&&!registered_notifier);assert(mtk_ppe_resources_reserve(&spec,&p)==-EAGAIN&&!p&&!parent.refs);fail_notifier=false;cases++;
 assert(!mtk_ppe_resources_init());assert(registered_notifier);cases++;
 failure(&path,-EOPNOTSUPP);assert(mtk_ppe_resources_reserve(NULL,&p)==-EINVAL);cases++;
 for(int i=0;i<4;i++){
  struct mtk_ppe_resource_spec bad=spec;struct mtk_ppe_resource_ops badops=ops;
  if(i==0)bad.parent=NULL;if(i==1)badops.owns_endpoint=NULL;if(i==2)badops.flush_dev=NULL;if(i==3)badops.quiesce=NULL;
  bad.ops=&badops;assert(mtk_ppe_resources_reserve(&bad,&p)==-EINVAL&&!p);cases++;
 }
 CONFIG_HW_NAT=1;assert(mtk_ppe_resources_reserve(&spec,&p)==-EBUSY);CONFIG_HW_NAT=0;cases++;
 CONFIG_NETFILTER_XT_TARGET_FLOWOFFLOAD=1;assert(mtk_ppe_resources_reserve(&spec,&p)==-EBUSY);CONFIG_NETFILTER_XT_TARGET_FLOWOFFLOAD=0;cases++;
 fail_alloc=true;assert(mtk_ppe_resources_reserve(&spec,&p)==-ENOMEM&&!parent.refs);cases++;
 assert(!mtk_ppe_resources_reserve(&spec,&p)&&p&&parent.refs==1);cases++;
 assert(mtk_ppe_resources_reserve(&spec,&other)==-EBUSY&&!other&&parent.refs==1);cases++;
 assert(mtk_ppe_resources_reserve(&spec,&p)==-EINVAL);cases++;
 for(unsigned ch=0;ch<32;ch++){
  struct mtk_ppe_resource_lease *l=NULL;dev.channel=ch;path.mtk_mdma.chid=ch;
  assert(!mtk_ppe_resources_get(&path,&l)&&l&&owner.refs==1&&dev.refs==1&&p->users==1);
  assert(mtk_ppe_resources_get(&path,&l)==-EINVAL&&l);mtk_ppe_resources_put(l);assert(!owner.refs&&!dev.refs&&!p->users);cases++;
 }
 dev.channel=7;path.mtk_mdma.chid=7;
 /* Flow workers must never acquire RTNL while holding a flowtable block.
  * Authenticate ownership before invoking the endpoint callback under RCU.
  */
 rtnl_held=false;
 for(unsigned ch=0;ch<32;ch++){
  struct mtk_ppe_resource_lease *l=NULL;dev.channel=ch;path.mtk_mdma.chid=ch;
  assert(!mtk_ppe_resources_get_flow(&path,&l)&&l&&!rcu_depth);
  mtk_ppe_resources_put(l);assert(!owner.refs&&!dev.refs&&!p->users);cases++;
 }
 dev.channel=7;path.mtk_mdma.chid=7;
 struct mtk_ppe_resource_lease *worker_lease=NULL;
 own=false;dev.callback_error=-EIO;
 assert(mtk_ppe_resources_get_flow(&path,&worker_lease)==-EACCES&&!worker_lease&&!rcu_depth);cases++;
 own=true;assert(mtk_ppe_resources_get_flow(&path,&worker_lease)==-EIO&&!worker_lease&&!rcu_depth);cases++;
 dev.callback_error=0;dev.channel=8;
 assert(mtk_ppe_resources_get_flow(&path,&worker_lease)==-ESTALE&&!worker_lease&&!rcu_depth);cases++;
 dev.channel=7;rtnl_held=true;
 own=false;failure(&path,-EACCES);own=true;
 dev.channel=8;unsigned prior=ownership_calls;failure(&path,-ESTALE);assert(ownership_calls==prior);dev.channel=7;
 dev.retain_ctx=true;failure(&path,-ESTALE);dev.retain_ctx=false;
 dev.wrong_dev=true;failure(&path,-ESTALE);dev.wrong_dev=false;
 dev.callback_error=-ERANGE;failure(&path,-ERANGE);dev.callback_error=1;failure(&path,-EPROTO);dev.callback_error=0;
 for(int ch=-1;ch<257;ch++)if(ch!=7){dev.channel=ch;failure(&path,ch<0||ch>=32?-ERANGE:-ESTALE);}dev.channel=7;
''' 
code += r'''
 for(int count=-1;count<36;count++){
  dev.count=count;
  if(count<=7||count>32)failure(&path,-ERANGE);
  else {struct mtk_ppe_resource_lease *l=NULL;assert(!mtk_ppe_resources_get(&path,&l));mtk_ppe_resources_put(l);cases++;}
 }dev.count=32;
 for(unsigned i=0;i<256;i++){
  path.mtk_mdma.ntype=i;if(i)failure(&path,-EINVAL);
 }path.mtk_mdma.ntype=0;
 for(unsigned i=0;i<256;i++){
  path.mtk_mdma.ppe_idx=i;if(i!=1)failure(&path,-EINVAL);
 }path.mtk_mdma.ppe_idx=1;
 for(unsigned i=32;i<256;i++){path.mtk_mdma.chid=i;failure(&path,-EINVAL);}path.mtk_mdma.chid=7;
 dev.reg_state=0;failure(&path,-ENODEV);dev.reg_state=NETREG_REGISTERED;
 dev.netdev_ops=NULL;failure(&path,-ENODEV);dev.netdev_ops=&netops;
 indexed_dev=NULL;failure(&path,-ENODEV);
 foreign=(struct net_device){.reg_state=NETREG_REGISTERED,.ifindex=5};indexed_dev=&foreign;failure(&path,-ENODEV);assert(!foreign.refs);indexed_dev=&dev;
 owner.going=true;failure(&path,-EOPNOTSUPP);owner.going=false;
 fail_alloc=true;failure(&path,-ENOMEM);
 failure(NULL,-EINVAL);path.dev=NULL;failure(&path,-EINVAL);path.dev=&dev;
 assert(registered_notifier->notifier_call(registered_notifier,1,&dev)==NOTIFY_DONE&&!flushes);cases++;
 assert(registered_notifier->notifier_call(registered_notifier,NETDEV_UNREGISTER,&dev)==NOTIFY_DONE&&flushes==1&&!owner.refs&&!p->users);cases++;
 /* Actual pthread remover must wait for every lease; no new lease/provider
  * may enter, and the reservation remains exclusive throughout quiesce.
  */
 struct mtk_ppe_resource_lease *l=NULL;assert(!mtk_ppe_resources_get(&path,&l));
 pthread_t remover;assert(!pthread_create(&remover,NULL,remove_thread,p));
 for(;;){mutex_lock(&resource_lock);bool draining=p->draining;mutex_unlock(&resource_lock);if(draining)break;sched_yield();}
 assert(!atomic_load(&removed)&&!quiesces);failure(&path,-EOPNOTSUPP);
 assert(mtk_ppe_resources_reserve(&spec,&other)==-EBUSY&&!other);cases++;
 assert(registered_notifier->notifier_call(registered_notifier,NETDEV_UNREGISTER,&dev)==NOTIFY_DONE&&flushes==2);cases++;
 mtk_ppe_resources_put(l);assert(!pthread_join(remover,NULL));assert(atomic_load(&removed)&&quiesces==1&&!parent.refs&&!owner.refs&&!dev.refs&&!resource_provider);cases++;
 failure(&path,-EOPNOTSUPP);
 assert(!mtk_ppe_resources_reserve(&spec,&other));
 atomic_store(&quiesce_gate,true);atomic_store(&removed,false);
 assert(!pthread_create(&remover,NULL,remove_thread,other));
 while(!atomic_load(&quiesce_entered))sched_yield();
 pthread_t notifier;owner.going=true;
 assert(!pthread_create(&notifier,NULL,notifier_thread,&dev));
 for(;;){mutex_lock(&resource_lock);bool joined=other->users==1;mutex_unlock(&resource_lock);if(joined)break;sched_yield();}
 assert(!atomic_load(&removed)&&!atomic_load(&notifier_done)&&flushes==2);cases++;
 failure(&path,-EOPNOTSUPP);
 atomic_store(&quiesce_continue,true);
 assert(!pthread_join(notifier,NULL)&&!pthread_join(remover,NULL));
 assert(atomic_load(&notifier_done)&&atomic_load(&removed)&&quiesces==2&&!parent.refs&&!owner.refs&&flushes==2);owner.going=false;cases++;
 /* Built-in fault quarantine drains leases and retains the sole reservation
  * without calling a failed owner. The model explicitly resets its universe
  * afterwards; production has no unquarantine/free path.
  */
 other=NULL;assert(!mtk_ppe_resources_reserve(&spec,&other));
 assert(mtk_ppe_resources_quarantine(other)==-EOPNOTSUPP&&!other->draining);cases++;
 mtk_ppe_resources_remove(other);other=NULL;
 spec.owner=NULL;p=NULL;assert(!mtk_ppe_resources_reserve(&spec,&p));cases++;
 struct mtk_ppe_resource_lease *held=NULL;rtnl_held=false;
 assert(!mtk_ppe_resources_get_flow(&path,&held));cases++;
 pthread_t quarantiner;assert(!pthread_create(&quarantiner,NULL,quarantine_thread,p));
 for(;;){mutex_lock(&resource_lock);bool draining=p->draining;mutex_unlock(&resource_lock);if(draining)break;sched_yield();}
 assert(!p->quarantined&&p->users==1&&parent.refs==1);cases++;
 struct mtk_ppe_resource_lease *blocked=NULL;assert(mtk_ppe_resources_get_flow(&path,&blocked)==-EOPNOTSUPP&&!blocked);cases++;
 assert(mtk_ppe_resources_reserve(&spec,&other)==-EBUSY&&!other);cases++;
 unsigned old_flush=flushes,old_quiesce=quiesces;
 mtk_ppe_resources_put(held);void *qresult=(void*)1;assert(!pthread_join(quarantiner,&qresult)&&qresult==NULL);
 assert(p->quarantined&&p->quiesced&&!p->users&&resource_provider==p&&parent.refs==1&&quiesces==old_quiesce);cases++;
 assert(!mtk_ppe_resources_quarantine(p));mtk_ppe_resources_remove(p);
 assert(resource_provider==p&&parent.refs==1);cases++;
 assert(registered_notifier->notifier_call(registered_notifier,NETDEV_UNREGISTER,&dev)==NOTIFY_DONE&&flushes==old_flush&&!p->users);cases++;
 assert(mtk_ppe_resources_reserve(&spec,&other)==-EBUSY&&!other);cases++;
 /* Fixture-only cleanup, after asserting permanent production exclusivity. */
 resource_provider=NULL;put_device(p->spec.parent);kfree(p);p=NULL;rtnl_held=true;
 mtk_ppe_resources_put(NULL);mtk_ppe_resources_remove(NULL);
 mtk_ppe_resources_exit();assert(!registered_notifier&&!allocations&&device_holds==device_puts);
 assert(mtk_ppe_resources_reserve(&spec,&p)==-EAGAIN&&!p&&!parent.refs);cases++;
 printf("PASS: %u cases; actual resource manager, callback/host ownership, module/device refs, allocation failures, netdev flush, pthread drain/exclusive quiesce and built-in permanent quarantine; ASan/UBSan model, no hardware\n",cases);
 return 0;
}
'''
# A failed acquisition while a different lease exists must preserve that lease's
# owner reference; compare entry/exit balances rather than assuming global zero.
code=code.replace('assert(!spec.owner->refs);\n if(path','assert(spec.owner->refs==module_refs);\n if(path').replace('unsigned refs=path&&path->dev?path->dev->refs:0;','unsigned refs=path&&path->dev?path->dev->refs:0,module_refs=spec.owner->refs;')
with tempfile.TemporaryDirectory(prefix='sc-ppe-resource-') as temporary:
    root=Path(temporary);src=root/'test.c';src.write_text(code);exe=root/'test'
    compiler=os.environ.get('CC','cc')
    subprocess.run([compiler,'-std=gnu11','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-misleading-indentation','-pthread','-fsanitize=address,undefined','-fno-omit-frame-pointer','-g',str(src),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,env=dict(os.environ,ASAN_OPTIONS=('detect_leaks=1' if sys.platform.startswith('linux') else 'detect_leaks=0')+':abort_on_error=1',UBSAN_OPTIONS='halt_on_error=1'),timeout=30)
    subprocess.run([compiler,'-DMODULE','-std=gnu11','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-misleading-indentation','-pthread','-fsanitize=address,undefined','-fno-omit-frame-pointer','-g',str(src),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,env=dict(os.environ,ASAN_OPTIONS=('detect_leaks=1' if sys.platform.startswith('linux') else 'detect_leaks=0')+':abort_on_error=1',UBSAN_OPTIONS='halt_on_error=1'),timeout=30)

    regressed=code.replace('p = resource_provider;\n\tif (p)\n\t\tp->users++;','p = resource_provider;\n\tif (p && !p->draining)\n\t\tp->users++;\n\telse\n\t\tp = NULL;',1)
    if regressed==code:raise ValueError('notifier regression control context differs')
    bad=root/'regressed.c';bad.write_text(regressed);badexe=root/'regressed'
    subprocess.run([compiler,'-std=gnu11','-pthread','-fsanitize=address,undefined','-g',str(bad),'-o',str(badexe)],check=True)
    result=subprocess.run([str(badexe)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
    if result.returncode==0:raise ValueError('skipped-draining-unregister regression escaped')
    print('PASS: negative control rejects skipped unregister flush during provider draining')
    for label,replacement in [('lost-quarantine-exclusivity','resource_provider = NULL;\n\tp->quarantined = true;'),('late-quarantine-callback','p->quiesced = false;\n\tp->quarantined = true;')]:
        altered=code.replace('p->quarantined = true;',replacement,1)
        if altered==code:raise ValueError('quarantine mutation context differs')
        bad.write_text(altered)
        subprocess.run([compiler,'-std=gnu11','-pthread','-fsanitize=address,undefined','-g',str(bad),'-o',str(badexe)],check=True)
        result=subprocess.run([str(badexe)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
        if not result.returncode:raise ValueError('quarantine mutation survived: '+label)
    print('PASS: lost quarantine exclusivity and late owner-callback mutations rejected')
    for label,before,after in [
        ('late-built-in-registration','subsys_initcall_sync(mtk_ppe_resources_init);','module_init(mtk_ppe_resources_init);'),
        ('unready-reservation','if (!smp_load_acquire(&resource_ready))','if (false)')]:
        if before not in code:raise ValueError('resource initialization mutation context differs')
        bad.write_text(code.replace(before,after,1))
        subprocess.run([compiler,'-std=gnu11','-pthread','-fsanitize=address,undefined','-g',str(bad),'-o',str(badexe)],check=True)
        result=subprocess.run([str(badexe)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
        if not result.returncode:raise ValueError('resource initialization mutation survived: '+label)
    print('PASS: late built-in initialization and pre-notifier reservation mutations rejected')

