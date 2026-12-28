#!/usr/bin/env python3
"""Execute the common FT frontend with pinned native block helpers and pthreads.

Engine calls are explicit boundary models. This tests registration/lifetime, not
actual nftables workqueues, host adapters, lockdep or physical acceleration.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

BASE = Path(__file__).resolve().parents[1]


def function(source, name):
    match = re.search(r'\b' + re.escape(name) + r'\([^;]*?\)\s*\{', source, re.S)
    if not match:
        raise ValueError('native block helper absent: ' + name)
    start = source.rfind('\n\n', 0, match.start()) + 2
    if not source[start:].startswith(('struct flow_block_cb *', 'void ')):
        raise ValueError('native helper linkage differs')
    end = source.index('{', match.start()) + 1
    depth = 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start:end]
MODEL = r'''
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdatomic.h>
#include <errno.h>
#include <pthread.h>
#include <time.h>
typedef uint64_t u64;
#define GFP_KERNEL 0
#define ERR_PTR(v) ((void *)(intptr_t)(v))
#define PTR_ERR(p) ((long)(intptr_t)(p))
#define IS_ERR(p) ((uintptr_t)(p)>=(uintptr_t)-4095)
static unsigned allocations,warnings;
static int fail_after=-1;
static void *kzalloc(size_t n,int flags){(void)flags;if(fail_after==0){fail_after=-1;return NULL;}if(fail_after>0)fail_after--;void *p=calloc(1,n);assert(p);allocations++;return p;}
static void kfree(void *p){if(p){assert(allocations);allocations--;free(p);}}
#define WARN_ON_ONCE(v) ((v)?(warnings++,true):false)
struct mutex{pthread_mutex_t p;};
static void mutex_init(struct mutex *m){assert(!pthread_mutex_init(&m->p,NULL));}
static void mutex_lock(struct mutex *m){assert(!pthread_mutex_lock(&m->p));}
static void mutex_unlock(struct mutex *m){assert(!pthread_mutex_unlock(&m->p));}
struct rw_semaphore{pthread_rwlock_t p;};
static void init_rwsem(struct rw_semaphore *s){assert(!pthread_rwlock_init(&s->p,NULL));}
static void down_read(struct rw_semaphore *s){assert(!pthread_rwlock_rdlock(&s->p));}
static void up_read(struct rw_semaphore *s){assert(!pthread_rwlock_unlock(&s->p));}
static void down_write(struct rw_semaphore *s){assert(!pthread_rwlock_wrlock(&s->p));}
static void up_write(struct rw_semaphore *s){assert(!pthread_rwlock_unlock(&s->p));}
struct kref{atomic_uint count;};
static void kref_init(struct kref *r){atomic_init(&r->count,1);}
static void kref_get(struct kref *r){assert(atomic_fetch_add(&r->count,1));}
static void kref_put(struct kref *r,void(*release)(struct kref*)){unsigned n=atomic_fetch_sub(&r->count,1);assert(n);if(n==1)release(r);}
struct list_head{struct list_head *next,*prev;};
#define container_of(p,t,m) ((t*)((char*)(p)-offsetof(t,m)))
#define INIT_LIST_HEAD(h) ((h)->next=(h),(h)->prev=(h))
#define list_entry(p,t,m) container_of(p,t,m)
#define list_for_each_entry(p,h,m) for(p=list_entry((h)->next,__typeof__(*p),m);&(p)->m!=(h);p=list_entry((p)->m.next,__typeof__(*p),m))
static void list_add_tail(struct list_head *n,struct list_head *h){n->next=h;n->prev=h->prev;h->prev->next=n;h->prev=n;}
static void list_del(struct list_head *n){n->prev->next=n->next;n->next->prev=n->prev;}
static void list_move(struct list_head *n,struct list_head *h){list_del(n);n->next=h->next;n->prev=h;h->next->prev=n;h->next=n;}
static bool list_empty(struct list_head *h){return h->next==h;}
struct net{int id;};
struct net_device{struct net *net;bool actual_ethernet;unsigned refs;};
static struct net *dev_net(struct net_device *d){return d->net;}
static bool net_eq(struct net *a,struct net *b){return a==b;}
static void dev_hold(struct net_device *d){d->refs++;}
static void dev_put(struct net_device *d){assert(d->refs);d->refs--;}
enum tc_setup_type{TC_SETUP_BLOCK,TC_SETUP_FT,TC_SETUP_CLSFLOWER};
struct flow_stats{u64 bytes;};
enum flow_cls_command{FLOW_CLS_REPLACE,FLOW_CLS_DESTROY,FLOW_CLS_STATS,FLOW_CLS_TMPLT_CREATE};
struct flow_cls_offload{enum flow_cls_command command;unsigned long cookie;struct flow_stats stats;};
struct mtk_ppe_native_flow{unsigned replaces,destroys,stats,flushes,pauses,prepares;atomic_uint frees;int free_error;};
struct mtk_ppe_native_flow_status{bool related;};
static int mtk_ppe_native_flow_status(struct mtk_ppe_native_flow *e,const struct net_device *dev,struct mtk_ppe_native_flow_status *s){assert(!e->frees);s->related=!!dev;return 0;}
static bool is_ethernet(void *ctx,const struct net_device *d){assert(ctx==(void*)17);return d->actual_ethernet;}
static pthread_mutex_t step=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t changed=PTHREAD_COND_INITIALIZER;
static bool hold_replace,entered_replace,allow_replace;
static int mtk_ppe_native_flow_replace(struct mtk_ppe_native_flow *e,const void *b,struct net *n,const struct flow_cls_offload *f){assert(b&&n&&f);assert(!e->frees);e->replaces++;assert(!pthread_mutex_lock(&step));if(hold_replace){entered_replace=true;pthread_cond_broadcast(&changed);while(!allow_replace)pthread_cond_wait(&changed,&step);}pthread_mutex_unlock(&step);return 0;}
static int mtk_ppe_native_flow_destroy(struct mtk_ppe_native_flow *e,const void *b,unsigned long cookie){assert(b&&cookie&&!e->frees);e->destroys++;return 0;}
static int mtk_ppe_native_flow_stats(struct mtk_ppe_native_flow *e,const void *b,unsigned long cookie,struct flow_stats *s){assert(b&&cookie&&!e->frees);e->stats++;s->bytes+=12;return 0;}
static void mtk_ppe_native_flow_flush_block(struct mtk_ppe_native_flow *e,const void *b){assert(b&&!e->frees);e->flushes++;}
static int mtk_ppe_native_flow_prepare_software(struct mtk_ppe_native_flow *e){assert(!e->frees);e->prepares++;return 0;}
static int mtk_ppe_native_flow_pause(struct mtk_ppe_native_flow *e){assert(!e->frees);e->pauses++;return 0;}
static int mtk_ppe_native_flow_free(struct mtk_ppe_native_flow *e){assert(!e->frees);e->frees++;return e->free_error;}
'''
BODY = r'''
static unsigned cases;
static void bo_init(struct flow_block_offload *bo,struct flow_block *block,struct net *net,enum flow_block_command cmd){*bo=(struct flow_block_offload){.command=cmd,.binder_type=FLOW_BLOCK_BINDER_TYPE_CLSACT_INGRESS,.block=block,.net=net};INIT_LIST_HEAD(&bo->cb_list);}
/* Mirror native block installation/removal, using the actual native helpers. */
static struct flow_block_cb *install(struct flow_block_offload *bo){assert(!list_empty(&bo->cb_list));struct flow_block_cb *cb=list_entry(bo->cb_list.next,struct flow_block_cb,list);list_del(&cb->list);list_add_tail(&cb->list,&bo->block->cb_list);return cb;}
static void finish_unbind(struct flow_block_offload *bo){while(!list_empty(&bo->cb_list)){struct flow_block_cb *cb=list_entry(bo->cb_list.next,struct flow_block_cb,list);list_del(&cb->list);flow_block_cb_free(cb);}}
static const struct mtk_ppe_native_ft_ops ops={is_ethernet};
static void *call_worker(void *arg){struct flow_block_cb *cb=arg;struct flow_cls_offload f={.command=FLOW_CLS_REPLACE,.cookie=1};assert(!cb->cb(TC_SETUP_CLSFLOWER,&f,cb->cb_priv));return NULL;}
static atomic_bool stop_entered,stop_done;
static void *stop_worker(void *arg){atomic_store(&stop_entered,true);assert(!mtk_ppe_native_ft_stop(arg));atomic_store(&stop_done,true);return NULL;}
int main(void){
 struct net net={0},other={1};struct net_device lan={&net,true,0},second={&net,true,0},alien={&net,false,0};struct flow_block block,foreign;INIT_LIST_HEAD(&block.cb_list);INIT_LIST_HEAD(&foreign.cb_list);
 struct mtk_ppe_native_flow engine={0};struct mtk_ppe_native_ft *ft=NULL;struct flow_block_offload bo;
 assert(mtk_ppe_native_ft_create(NULL,&ops,(void*)17,&ft)==-EINVAL);cases++;
 fail_after=0;assert(mtk_ppe_native_ft_create(&engine,&ops,(void*)17,&ft)==-ENOMEM&&!ft&&!allocations);cases++;
 assert(!mtk_ppe_native_ft_create(&engine,&ops,(void*)17,&ft));cases++;
 assert(!mtk_ppe_native_ft_prepare_software(ft)&&engine.prepares==1&&!engine.replaces&&!ft->bindings);cases++;
 struct mtk_ppe_native_flow_status snapshot;assert(!mtk_ppe_native_ft_status(ft,&lan,&snapshot)&&snapshot.related);cases++;
 bo_init(&bo,&block,&net,FLOW_BLOCK_BIND);assert(mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_BLOCK,&bo)==-EOPNOTSUPP&&list_empty(&bo.cb_list));cases++;
 bo.net=&other;assert(mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo)==-EOPNOTSUPP);cases++;
 bo.net=&net;bo.binder_type=FLOW_BLOCK_BINDER_TYPE_CLSACT_EGRESS;assert(mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo)==-EOPNOTSUPP);cases++;
 bo.binder_type=FLOW_BLOCK_BINDER_TYPE_CLSACT_INGRESS;assert(mtk_ppe_native_ft_setup(ft,&alien,TC_SETUP_FT,&bo)==-EOPNOTSUPP);cases++;
 for(int fail=0;fail<2;fail++){fail_after=fail;assert(mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo)==-ENOMEM&&!ft->bindings&&!lan.refs&&allocations==1);cases++;}
 assert(!mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo));struct flow_block_cb *cb=install(&bo);assert(ft->bindings==1&&lan.refs==1);cases++;
 bo_init(&bo,&block,&net,FLOW_BLOCK_BIND);assert(mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo)==-EOPNOTSUPP);cases++;
 bo_init(&bo,&block,&net,FLOW_BLOCK_BIND);assert(!mtk_ppe_native_ft_setup(ft,&second,TC_SETUP_FT,&bo));assert(install(&bo)!=cb);cases++;
 struct flow_cls_offload f={.command=FLOW_CLS_REPLACE,.cookie=1};assert(!cb->cb(TC_SETUP_CLSFLOWER,&f,cb->cb_priv)&&engine.replaces==1);cases++;
 assert(cb->cb(TC_SETUP_FT,&f,cb->cb_priv)==-EOPNOTSUPP&&engine.replaces==1);cases++;
 f.command=FLOW_CLS_STATS;assert(!cb->cb(TC_SETUP_CLSFLOWER,&f,cb->cb_priv)&&f.stats.bytes==12);cases++;
 f.command=FLOW_CLS_TMPLT_CREATE;assert(cb->cb(TC_SETUP_CLSFLOWER,&f,cb->cb_priv)==-EOPNOTSUPP);cases++;
 assert(!mtk_ppe_native_ft_revoke(ft)&&engine.pauses==1);f.command=FLOW_CLS_REPLACE;assert(cb->cb(TC_SETUP_CLSFLOWER,&f,cb->cb_priv)==-EOPNOTSUPP&&engine.replaces==1);cases++;
 f.command=FLOW_CLS_DESTROY;assert(!cb->cb(TC_SETUP_CLSFLOWER,&f,cb->cb_priv)&&engine.destroys==1);cases++;
 bo_init(&bo,&block,&net,FLOW_BLOCK_UNBIND);assert(!mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo));finish_unbind(&bo);assert(ft->bindings==1&&!lan.refs);cases++;
 bo_init(&bo,&block,&net,FLOW_BLOCK_BIND);assert(mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo)==-EOPNOTSUPP);cases++;
 bo_init(&bo,&block,&net,FLOW_BLOCK_UNBIND);assert(!mtk_ppe_native_ft_setup(ft,&second,TC_SETUP_FT,&bo));finish_unbind(&bo);assert(!ft->bindings&&!ft->block&&!second.refs);cases++;
 bo_init(&bo,&block,&net,FLOW_BLOCK_BIND);assert(!mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo));cb=install(&bo);f.command=FLOW_CLS_REPLACE;assert(!cb->cb(TC_SETUP_CLSFLOWER,&f,cb->cb_priv)&&engine.replaces==2);cases++;
 /* Removing one native grant also revokes every remaining binding. */
 bo_init(&bo,&block,&net,FLOW_BLOCK_BIND);assert(!mtk_ppe_native_ft_setup(ft,&second,TC_SETUP_FT,&bo));assert(install(&bo)!=cb);
 bo_init(&bo,&block,&net,FLOW_BLOCK_UNBIND);assert(!mtk_ppe_native_ft_setup(ft,&second,TC_SETUP_FT,&bo));finish_unbind(&bo);assert(cb->cb(TC_SETUP_CLSFLOWER,&f,cb->cb_priv)==-EOPNOTSUPP);cases++;
 bo_init(&bo,&block,&net,FLOW_BLOCK_UNBIND);assert(!mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo));finish_unbind(&bo);
 bo_init(&bo,&block,&net,FLOW_BLOCK_BIND);assert(!mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo));cb=install(&bo);
 /* A real pthread callback holds the read gate; stop must drain it. */
 hold_replace=true;pthread_t call,stop;assert(!pthread_create(&call,NULL,call_worker,cb));pthread_mutex_lock(&step);while(!entered_replace)pthread_cond_wait(&changed,&step);pthread_mutex_unlock(&step);assert(!pthread_create(&stop,NULL,stop_worker,ft));while(!atomic_load(&stop_entered)){struct timespec delay={0,1000000};nanosleep(&delay,NULL);}struct timespec delay={0,30000000};nanosleep(&delay,NULL);assert(!atomic_load(&stop_done)&&!engine.frees);cases++;
 pthread_mutex_lock(&step);allow_replace=true;pthread_cond_broadcast(&changed);pthread_mutex_unlock(&step);pthread_join(call,NULL);pthread_join(stop,NULL);assert(atomic_load(&stop_done)&&engine.frees==1);cases++;
 assert(mtk_ppe_native_ft_status(ft,&lan,&snapshot)==-ENODEV);cases++;
 assert(mtk_ppe_native_ft_prepare_software(ft)==-ENODEV&&engine.prepares==1);cases++;
 assert(cb->cb(TC_SETUP_CLSFLOWER,&f,cb->cb_priv)==-EOPNOTSUPP);assert(!mtk_ppe_native_ft_stop(ft)&&engine.frees==1);cases++;
 mtk_ppe_native_ft_put(ft);assert(allocations==3);bo_init(&bo,&block,&net,FLOW_BLOCK_UNBIND);assert(!mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo));finish_unbind(&bo);assert(!allocations&&!lan.refs);cases++;
 /* Atomic nftables replacement binds a fresh block before releasing the old one. The
  * fresh block takes over even after revocation: the old block's flows stop, its
  * bindings stay refused, and its late release leaves the fresh grant intact. */
 engine=(struct mtk_ppe_native_flow){0};ft=NULL;assert(!mtk_ppe_native_ft_create(&engine,&ops,(void*)17,&ft));
 bo_init(&bo,&block,&net,FLOW_BLOCK_BIND);assert(!mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo));cb=install(&bo);assert(!mtk_ppe_native_ft_revoke(ft));
 bo_init(&bo,&foreign,&net,FLOW_BLOCK_BIND);assert(!mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo));struct flow_block_cb *fresh=install(&bo);assert(engine.flushes==1&&ft->bindings==1&&ft->stale==1&&ft->block==&foreign&&lan.refs==2);cases++;
 f.command=FLOW_CLS_REPLACE;unsigned before=engine.replaces;assert(cb->cb(TC_SETUP_CLSFLOWER,&f,cb->cb_priv)==-EOPNOTSUPP&&engine.replaces==before);cases++;
 assert(!fresh->cb(TC_SETUP_CLSFLOWER,&f,fresh->cb_priv)&&engine.replaces==before+1);cases++;
 bo_init(&bo,&block,&net,FLOW_BLOCK_UNBIND);assert(!mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo));finish_unbind(&bo);assert(!ft->stale&&ft->bindings==1&&ft->block==&foreign&&engine.flushes==1&&lan.refs==1);
 assert(!fresh->cb(TC_SETUP_CLSFLOWER,&f,fresh->cb_priv)&&engine.replaces==before+2);cases++;
 /* The current block, once revoked, still cannot renew its own grant. */
 assert(!mtk_ppe_native_ft_revoke(ft));bo_init(&bo,&foreign,&net,FLOW_BLOCK_BIND);assert(mtk_ppe_native_ft_setup(ft,&second,TC_SETUP_FT,&bo)==-EOPNOTSUPP&&!second.refs);cases++;
 assert(!mtk_ppe_native_ft_stop(ft)&&engine.frees==1);mtk_ppe_native_ft_put(ft);bo_init(&bo,&foreign,&net,FLOW_BLOCK_UNBIND);assert(!mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo));finish_unbind(&bo);assert(!allocations&&!lan.refs);cases++;
 /* Faulted engine teardown is retained once; late block release cannot retry. */
 engine=(struct mtk_ppe_native_flow){.free_error=-EBUSY};ft=NULL;assert(!mtk_ppe_native_ft_create(&engine,&ops,(void*)17,&ft));bo_init(&bo,&block,&net,FLOW_BLOCK_BIND);assert(!mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo));cb=install(&bo);assert(mtk_ppe_native_ft_stop(ft)==-EBUSY&&mtk_ppe_native_ft_stop(ft)==-EBUSY&&engine.frees==1);cases++;
 bo_init(&bo,&block,&net,FLOW_BLOCK_UNBIND);assert(!mtk_ppe_native_ft_setup(ft,&lan,TC_SETUP_FT,&bo));finish_unbind(&bo);mtk_ppe_native_ft_put(ft);assert(!allocations&&!lan.refs&&!warnings);cases++;
 printf("PASS: %u actual native-FT frontend scenarios, native block helpers, grant revocation, fresh-block handover and pthread callback drain; engine boundary model, no hardware\n",cases);
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--soc', choices=('mt6890', 'mt6990'), default='mt6890')
    args = parser.parse_args()
    lock = json.loads((BASE / 'core/native-ft-source.lock.json').read_text())
    for name, value in lock['native'][args.soc].items():
        if hashlib.sha256((args.reference / name).read_bytes()).hexdigest() != value:
            raise ValueError('native block source differs: ' + name)
    header = (args.reference / 'include/net/flow_offload.h').read_text()
    block = header[header.index('enum flow_block_command {'):header.index('enum flow_cls_command {')]
    source = (args.reference / 'net/core/flow_offload.c').read_text()
    helpers = '\n'.join(function(source, n) for n in (
        'flow_block_cb_alloc', 'flow_block_cb_free', 'flow_block_cb_lookup', 'flow_block_cb_priv'))
    owned = lambda name: re.sub(r'^#include .*\n', '', (BASE / 'core' / name).read_text(), flags=re.M)
    program = MODEL + block + helpers + owned('mtk_ppe_native_ft.h') + owned('mtk_ppe_native_ft.c') + BODY
    flags = ['-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror', '-Wno-misleading-indentation',
             '-Wno-unused-function', '-fsanitize=address,undefined', '-fno-omit-frame-pointer', '-pthread']
    env = dict(os.environ, ASAN_OPTIONS='detect_leaks=0:abort_on_error=1', UBSAN_OPTIONS='halt_on_error=1')
    with tempfile.TemporaryDirectory(prefix='sc-native-ft-') as directory:
        root = Path(directory); src = root / 'test.c'; exe = root / 'test'
        src.write_text(program)
        subprocess.run([os.environ.get('CC', 'cc'), *flags, str(src), '-o', str(exe)], check=True)
        subprocess.run([str(exe)], env=env, check=True, timeout=30)
        for label, before, after in (
                ('stale-grant', '  if (!ft->revoked && binding->block == ft->block)', '  if (true)'),
                ('superseded-block', '  if (!ft->revoked && binding->block == ft->block)', '  if (!ft->revoked)'),
                ('handover-flush', '    mtk_ppe_native_flow_flush_block(ft->engine, ft->block);', '    (void)0;'),
                ('binding-revocation', ' ft->revoked = true; /* remaining bindings cannot renew a withdrawn grant */', ' /* missing binding revocation */'),
                ('native-type', 'type != TC_SETUP_FT || !bo', 'type != TC_SETUP_BLOCK || !bo'),
                ('callback-drain', ' down_write(&ft->gate);', ' /* missing writer gate */')):
            if before not in program:
                raise ValueError('mutation context differs: ' + label)
            mutant = program.replace(before, after, 1)
            if label == 'callback-drain':
                # Mutate stop, not revoke, so the held callback is the control.
                start = program.index('int mtk_ppe_native_ft_stop(struct mtk_ppe_native_ft *ft)\n{')
                mutant = program[:start] + program[start:].replace(before, after, 1).replace(
                    ' up_write(&ft->gate);', ' /* missing writer unlock */', 1)
            src.write_text(mutant)
            subprocess.run([os.environ.get('CC', 'cc'), *flags, str(src), '-o', str(exe)], check=True)
            result = subprocess.run([str(exe)], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
            if not result.returncode:
                raise ValueError('frontend mutation survived: ' + label)
        print('PASS: stale grants, superseded-block grants, missing handover flush, missing release revocation, wrong native setup type and omitted callback drain mutations rejected')


if __name__ == '__main__':
    main()
