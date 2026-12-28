#!/usr/bin/env python3
"""Execute the owned flow engine/parser with native constructors and boundary models.

The resource manager and physical backend have their own actual-source tests;
this model substitutes those boundaries to exercise engine ownership/lifetimes.
It does not register FT callbacks or qualify hardware, lockdep or adapter code.
"""
import argparse
import ast
import json
import hashlib
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
BASE=Path(__file__).resolve().parents[1]
api=runpy.run_path(str(BASE/'tests/check_flow_rule.py'))
P=r'''
#define GFP_KERNEL 0
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x)=(v))
#define __iomem
struct device {unsigned refs;};struct module {int unused;};struct regmap {int unused;};typedef u64 dma_addr_t;
struct mutex {bool held;};
static void mutex_init(struct mutex *m){m->held=false;}
static void mutex_lock(struct mutex *m){assert(!m->held);m->held=true;}
static void mutex_unlock(struct mutex *m){assert(m->held);m->held=false;}
static unsigned allocations,rcu_depth;static bool fail_alloc;
static void *kzalloc(size_t n,int f){(void)f;if(fail_alloc){fail_alloc=false;return NULL;}void *p=calloc(1,n);assert(p);allocations++;return p;}
static void kfree(void *p){if(p){allocations--;free(p);}}
static void rcu_read_lock(void){rcu_depth++;}
static void rcu_read_unlock(void){assert(rcu_depth);rcu_depth--;}
static bool net_eq(struct net *a,struct net *b){return a==b;}
static struct net *dev_net(const struct net_device *d){return d->ns;}
static bool netif_running(const struct net_device *d){return d->running;}
static bool netif_carrier_ok(const struct net_device *d){return d->carrier;}
static u64 ticks;
static u64 get_jiffies_64(void){return ++ticks;}
struct list_head {struct list_head *next,*prev;};
#define INIT_LIST_HEAD(h) ((h)->next=(h),(h)->prev=(h))
#define container_of(p,t,m) ((t*)((char*)(p)-offsetof(t,m)))
#define list_entry(p,t,m) container_of(p,t,m)
#define list_for_each_entry(p,h,m) for(p=list_entry((h)->next,__typeof__(*p),m);&(p)->m!=(h);p=list_entry((p)->m.next,__typeof__(*p),m))
#define list_for_each_entry_safe(p,n,h,m) for(p=list_entry((h)->next,__typeof__(*p),m),n=list_entry((p)->m.next,__typeof__(*p),m);&(p)->m!=(h);p=n,n=list_entry((n)->m.next,__typeof__(*n),m))
static void list_add_tail(struct list_head *n,struct list_head *h){n->next=h;n->prev=h->prev;h->prev->next=n;h->prev=n;}
static void list_del(struct list_head *n){n->prev->next=n->next;n->next->prev=n->prev;}
struct flow_stats {u64 bytes,pkts,drops,lastused;};
static void flow_stats_update(struct flow_stats *s,u64 b,u64 p,u64 d,u64 t,int kind){assert(kind==FLOW_ACTION_HW_STATS_DELAYED);s->bytes+=b;s->pkts+=p;s->drops+=d;if(t>s->lastused)s->lastused=t;}
'''
STUBS=r'''
struct mtk_ppe_resource_provider {struct mtk_ppe_resource_spec spec;bool quarantined;};
struct mtk_ppe_resource_lease {struct net_device *dev;};
static struct mtk_ppe_resource_provider *reserved;
static unsigned leases,hw_allocations,commits,stops,invalidations,next_index[2];
static bool fail_lease,fail_hw_alloc,fail_commit,fail_stats,fail_stop,fail_hw_free,unbound_stats;
static u64 mib_bytes,mib_packets;
static struct net_device *registry[4];
static struct net_device *dev_get_by_index(struct net *n,int i){for(unsigned j=0;j<4;j++)if(registry[j]&&registry[j]->ns==n&&registry[j]->index==i){registry[j]->refs++;return registry[j];}return NULL;}
static void dev_hold(struct net_device *d){d->refs++;}
static void dev_put(struct net_device *d){if(d){assert(d->refs);d->refs--;}}
int mtk_ppe_resources_reserve(const struct mtk_ppe_resource_spec *s,struct mtk_ppe_resource_provider **out){if(reserved)return -EBUSY;reserved=kzalloc(sizeof(*reserved),0);if(!reserved)return -ENOMEM;reserved->spec=*s;s->parent->refs++;*out=reserved;return 0;}
void mtk_ppe_resources_remove(struct mtk_ppe_resource_provider *p){assert(p==reserved&&!leases&&!p->quarantined&&!hw_allocations);p->spec.ops->quiesce(p->spec.ctx);p->spec.parent->refs--;reserved=NULL;kfree(p);}
int mtk_ppe_resources_quarantine(struct mtk_ppe_resource_provider *p){assert(p==reserved&&!leases&&!p->spec.owner);p->quarantined=true;return 0;}
int mtk_ppe_resources_get_flow(const struct net_device_path *path,struct mtk_ppe_resource_lease **out){assert(reserved&&!reserved->quarantined);struct mtk_ppe_native_flow *p=reserved->spec.ctx;assert(p->lock.held);if(fail_lease)return -EACCES;rcu_read_lock();bool own=reserved->spec.ops->owns_endpoint(p,path->dev,path);rcu_read_unlock();if(!own)return -EACCES;*out=kzalloc(sizeof(**out),0);if(!*out)return -ENOMEM;(*out)->dev=(struct net_device*)path->dev;dev_hold((*out)->dev);leases++;return 0;}
void mtk_ppe_resources_put(struct mtk_ppe_resource_lease *l){if(!l)return;assert(reserved&&((struct mtk_ppe_native_flow*)reserved->spec.ctx)->lock.held);dev_put(l->dev);leases--;kfree(l);}
int mtk_ppe_native_hw_alloc(struct mtk_ppe_native_hw *h,const struct mtk_ppe_native_host *s){if(fail_hw_alloc)return -ENOMEM;h->host=*s;h->dma_safe=true;hw_allocations++;return 0;}
int mtk_ppe_native_hw_prepare_software(struct mtk_ppe_native_hw *h){assert(hw_allocations);if(h->faults)return -EIO;h->enabled=h->dma_exposed=true;h->dma_safe=false;return 0;}
int mtk_ppe_native_hw_start(struct mtk_ppe_native_hw *h){assert(hw_allocations);if(h->faults)return -EIO;h->enabled=h->dma_exposed=true;h->dma_safe=false;return h->host.route_ethernet(h->host.ctx,true);}
int mtk_ppe_native_hw_stop(struct mtk_ppe_native_hw *h){stops++;h->host.route_ethernet(h->host.ctx,false);h->enabled=false;h->dma_safe=!fail_stop;if(fail_stop){h->faults++;return -ETIMEDOUT;}return 0;}
int mtk_ppe_native_hw_free(struct mtk_ppe_native_hw *h){if(fail_hw_free||(!h->dma_safe&&h->dma_exposed))return -EBUSY;assert(hw_allocations);hw_allocations--;h->dma_exposed=false;return 0;}
int mtk_ppe_native_hw_commit(struct mtk_ppe_native_hw *h,unsigned e,const u8 encoded[96],u16 *idx){assert(h->enabled&&e<2&&encoded);if(fail_commit)return -ENOSPC;*idx=next_index[e]++;commits++;return 0;}
void mtk_ppe_native_hw_invalidate(struct mtk_ppe_native_hw *h,unsigned e,u16 idx){(void)h;assert(e<2&&idx<16384);invalidations++;}
int mtk_ppe_native_hw_stats(struct mtk_ppe_native_hw *h,unsigned e,u16 idx,u64 *b,u64 *p){assert(h->enabled&&e<2&&idx<16384);if(fail_stats){h->faults++;mtk_ppe_native_hw_stop(h);return -ETIMEDOUT;}if(unbound_stats)return -ENOENT;*b=mib_bytes;*p=mib_packets;mib_bytes=mib_packets=0;return 0;}
struct host_state {bool ready;struct net_device *selected;int tag;};
static int map_eth(void *ctx,const struct net_device *dev){(void)ctx;return dev->ethernet?dev->port:0;}
static int map_modem(void *ctx,const struct net_device *dev,struct mtk_ppe_mdma_endpoint *e){(void)ctx;assert(rcu_depth);if(!dev->modem)return -ENODEV;*e=(struct mtk_ppe_mdma_endpoint){0,dev->channel,dev->count,1};return 0;}
static bool ready(void *ctx){return ((struct host_state*)ctx)->ready;}
static int select_eth(void *ctx,struct net_device *dev){((struct host_state*)ctx)->selected=dev;return 0;}
static int route_eth(void *ctx,bool enable){assert(!enable||((struct host_state*)ctx)->selected);return 0;}
static int map_tag(void *ctx,const struct net_device *dev){(void)dev;return ((struct host_state*)ctx)->tag;}
static const struct mtk_ppe_native_flow_ops host_ops={map_eth,map_modem,ready,select_eth,map_tag};
'''
BODY=r'''
static unsigned cases;
#define REFUSED(p,r) ((p)->refused_by[MTK_PPE_REFUSED_##r])
static void refusal_total(const struct mtk_ppe_native_flow *p){u64 sum=0;for(unsigned i=0;i<MTK_PPE_REFUSED_REASONS;i++)sum+=p->refused_by[i];assert(sum==p->refused);}
static void build_rule(struct flow_cls_offload *f,struct flow_rule *r,struct flow_dissector *d,struct keys *k,struct keys *mask,struct net_device *lan,struct net_device *wan,int dir,unsigned cookie){
 struct flow_offload flow={0};struct nf_flow_rule nf={r};init(f,r,d,k,mask);
 struct flow_offload_tuple *a=&flow.tuplehash[0].tuple,*b=&flow.tuplehash[1].tuple,*t=&flow.tuplehash[dir].tuple;
 a->src_v4.s_addr=htonl(0x0a000001);a->dst_v4.s_addr=htonl(0xc0000201);a->src_port=htons(5000+(cookie<=2?0:cookie));a->dst_port=htons(443);
 b->src_v4.s_addr=a->dst_v4.s_addr;b->dst_v4.s_addr=htonl(0xcb007101);b->src_port=a->dst_port;b->dst_port=htons(40000+(cookie<=2?0:cookie));
 a->l4proto=b->l4proto=IPPROTO_TCP;a->xmit_type=b->xmit_type=FLOW_OFFLOAD_XMIT_DIRECT;
 for(unsigned z=0;z<6;z++){t->out.h_source[z]=(u8)(10+z);t->out.h_dest[z]=(u8)(20+z);}t->out.h_source[0]=2;t->out.h_dest[0]=6;
 k->ipv4.src=t->src_v4.s_addr;k->ipv4.dst=t->dst_v4.s_addr;k->ports.src=t->src_port;k->ports.dst=t->dst_port;
 k->meta.ingress_ifindex=dir?wan->index:lan->index;f->cookie=cookie;
 assert(!flow_offload_eth_src(NULL,&flow,dir,&nf)&&!flow_offload_eth_dst(NULL,&flow,dir,&nf));
 assert(!flow_offload_ipv4_snat(NULL,&flow,dir,&nf)&&!flow_offload_port_snat(NULL,&flow,dir,&nf));assert(!flow_offload_ipv4_checksum(NULL,&flow,&nf));
 struct flow_action_entry *act=flow_action_entry_next(&nf);act->id=FLOW_ACTION_REDIRECT;act->dev=dir?lan:wan;
}
int main(void){
 struct device parent={0};struct regmap map={0};struct host_state host={.ready=true};struct net net={0},other_net={0};
 struct net_device lan={.index=1,.ns=&net,.running=true,.carrier=true,.ethernet=true,.port=1},wan={.index=2,.ns=&net,.running=true,.carrier=true,.modem=true,.channel=7,.count=32},alien={.index=3,.ns=&net,.running=true,.carrier=true,.modem=true,.channel=8,.count=32};
 registry[0]=&lan;registry[1]=&wan;registry[2]=&alien;
 for(unsigned format=0;format<2;format++){
  const struct mtk_ppe_profile *profile=format?&mtk_ppe_profile_mt6990:&mtk_ppe_profile_mt6890;
  struct mtk_ppe_native_flow_spec spec={.hardware={.dev=&parent,.fe=(void*)1,.fe_bytes=0x10000,.ethsys=&map,.profile=profile,.ctx=&host,.route_ethernet=route_eth},.ops=&host_ops,.ctx=&host};
  struct mtk_ppe_native_flow *ppe=NULL,*duplicate=NULL;struct flow_rule r;struct flow_cls_offload f;struct flow_dissector d;struct keys k,m;
  const void *block=&r,*foreign_block=&k;
  spec.owner=(struct module*)1;assert(mtk_ppe_native_flow_create(&spec,&ppe)==-EOPNOTSUPP&&!ppe);spec.owner=NULL;cases++;
  fail_hw_alloc=true;assert(mtk_ppe_native_flow_create(&spec,&ppe)==-ENOMEM&&!ppe&&!reserved&&!allocations);fail_hw_alloc=false;cases++;
  spec.software_transport=true;
  unsigned baseline_commits=commits;
  assert(!mtk_ppe_native_flow_create(&spec,&ppe)&&!ppe->hw.enabled);cases++;
  assert(!mtk_ppe_native_flow_prepare_software(ppe)&&ppe->hw.enabled&&!ppe->count&&!host.selected&&commits==baseline_commits);cases++;
  unsigned baseline_stops=stops;
  assert(!mtk_ppe_native_flow_pause(ppe)&&ppe->hw.enabled&&!ppe->count&&!host.selected&&commits==baseline_commits&&stops==baseline_stops);cases++;
  host.ready=false;assert(!mtk_ppe_native_flow_pause(ppe)&&!ppe->hw.enabled&&ppe->hw.dma_safe);cases++;
  assert(mtk_ppe_native_flow_prepare_software(ppe)==-ENODEV&&!ppe->hw.enabled);cases++;
  host.ready=true;assert(!mtk_ppe_native_flow_prepare_software(ppe)&&ppe->hw.enabled);cases++;
  build_rule(&f,&r,&d,&k,&m,&lan,&wan,0,1);assert(!mtk_ppe_native_flow_replace(ppe,block,&net,&f)&&ppe->count==1);cases++;
  assert(!mtk_ppe_native_flow_destroy(ppe,block,1)&&!ppe->count&&ppe->hw.enabled);cases++;
  assert(!mtk_ppe_native_flow_pause(ppe)&&!ppe->count&&ppe->hw.enabled&&!host.selected);cases++;
  assert(!mtk_ppe_native_flow_free(ppe)&&!reserved&&!hw_allocations&&!allocations&&!parent.refs);ppe=NULL;cases++;
  spec.software_transport=false;
  assert(!mtk_ppe_native_flow_create(&spec,&ppe)&&parent.refs==1);cases++;
  assert(mtk_ppe_native_flow_create(&spec,&duplicate)==-EBUSY&&!duplicate);cases++;
  build_rule(&f,&r,&d,&k,&m,&lan,&wan,0,1);assert(!mtk_ppe_native_flow_replace(ppe,block,&net,&f)&&ppe->count==1&&ppe->hw.enabled&&!leases);cases++;
  unsigned committed=commits;assert(!mtk_ppe_native_flow_replace(ppe,block,&net,&f)&&commits==committed);cases++;
  assert(mtk_ppe_native_flow_replace(ppe,foreign_block,&net,&f)<0&&commits==committed);cases++;
  u64 t0=REFUSED(ppe,TOPOLOGY);assert(mtk_ppe_native_flow_replace(ppe,block,&other_net,&f)==-EXDEV&&REFUSED(ppe,TOPOLOGY)==t0+1);refusal_total(ppe);cases++;
  build_rule(&f,&r,&d,&k,&m,&lan,&wan,1,2);assert(!mtk_ppe_native_flow_replace(ppe,block,&net,&f)&&ppe->count==2);cases++;
  assert(find_flow(ppe,block,1)->engine==0&&find_flow(ppe,block,2)->engine==1);cases++;
  struct mtk_ppe_native_flow_status snapshot;
  wan.modem=false;assert(!mtk_ppe_native_flow_status(ppe,&wan,&snapshot)&&snapshot.related&&snapshot.active[0]==1&&snapshot.active[1]==1&&snapshot.slots[0]==1&&snapshot.slots[1]==1&&snapshot.accepted==2);wan.modem=true;cases++;
  assert(!mtk_ppe_native_flow_status(ppe,&alien,&snapshot)&&!snapshot.related&&snapshot.table_entries==16384&&snapshot.flow_limit==256);cases++;
  struct flow_stats stats={0};mib_bytes=100;mib_packets=2;assert(!mtk_ppe_native_flow_stats(ppe,block,1,&stats)&&stats.bytes==100&&stats.pkts==2);cases++;
  assert(!mtk_ppe_native_flow_stats(ppe,block,1,&stats)&&stats.bytes==100&&stats.pkts==2);cases++;
  mib_bytes=17;mib_packets=1;assert(!mtk_ppe_native_flow_status(ppe,&lan,&snapshot)&&snapshot.bytes[0]==100&&snapshot.packets[0]==2&&!snapshot.bytes[1]&&snapshot.last_poll[0]&&mib_bytes==17&&mib_packets==1);mib_bytes=mib_packets=0;cases++;
  unsigned invalid_before=invalidations;assert(!mtk_ppe_native_flow_destroy(ppe,block,1)&&!mtk_ppe_native_flow_destroy(ppe,block,1)&&ppe->count==1&&invalidations==invalid_before+1);cases++;
  assert(!mtk_ppe_native_flow_status(ppe,&lan,&snapshot)&&!snapshot.active[0]&&snapshot.active[1]==1&&snapshot.slots[0]==1);cases++;
  build_rule(&f,&r,&d,&k,&m,&lan,&alien,0,3);assert(mtk_ppe_native_flow_replace(ppe,block,&net,&f)==-EOPNOTSUPP&&ppe->count==1);cases++;
  mtk_ppe_native_flow_flush_block(ppe,foreign_block);assert(ppe->count==1);mtk_ppe_native_flow_flush_block(ppe,block);assert(!ppe->count&&!ppe->hw.enabled&&!ppe->lan&&!ppe->wan);cases++;
  assert(!mtk_ppe_native_flow_status(ppe,&wan,&snapshot)&&!snapshot.related&&!snapshot.slots[0]&&!snapshot.slots[1]&&snapshot.bytes[0]==100);cases++;
  unsigned before=stops;assert(!mtk_ppe_native_flow_pause(ppe)&&stops==before);cases++;
  for(int mask=1;mask<=128;mask<<=1){
   host.tag=mask;
   build_rule(&f,&r,&d,&k,&m,&lan,&wan,0,1);assert(!mtk_ppe_native_flow_replace(ppe,block,&net,&f));
   build_rule(&f,&r,&d,&k,&m,&lan,&wan,1,2);assert(!mtk_ppe_native_flow_replace(ppe,block,&net,&f));
   assert(get_unaligned_le16(find_flow(ppe,block,2)->encoded+46)==mask);
   assert(get_unaligned_le16(find_flow(ppe,block,1)->encoded+46)==ETH_P_IP);
   assert((get_unaligned_le32(find_flow(ppe,block,2)->encoded)>>profile->vlan_shift&7)==1);
   assert(!(get_unaligned_le32(find_flow(ppe,block,2)->encoded)&(1U<<profile->vlan_tag_bit)));
   assert(!mtk_ppe_native_flow_pause(ppe)&&!lan.refs&&!wan.refs);cases++;
  }
  for(unsigned bad=0;bad<4;bad++){
   host.tag=(int[]){-EOPNOTSUPP,3,129,256}[bad];build_rule(&f,&r,&d,&k,&m,&lan,&wan,1,2);
   unsigned before_commits=commits;
   assert(mtk_ppe_native_flow_replace(ppe,block,&net,&f)==-EOPNOTSUPP&&!ppe->count&&commits==before_commits&&!leases);cases++;
  }
  host.tag=0;

  u64 e0=REFUSED(ppe,ENDPOINT);fail_lease=true;build_rule(&f,&r,&d,&k,&m,&lan,&wan,0,1);assert(mtk_ppe_native_flow_replace(ppe,block,&net,&f)==-EACCES&&!ppe->count&&!ppe->hw.enabled&&REFUSED(ppe,ENDPOINT)==e0+1);fail_lease=false;cases++;
  u64 c0=REFUSED(ppe,TABLE),l0=REFUSED(ppe,FULL);fail_commit=true;assert(mtk_ppe_native_flow_replace(ppe,block,&net,&f)==-ENOSPC&&!ppe->count&&!ppe->hw.enabled&&!ppe->lan&&REFUSED(ppe,TABLE)==c0+1&&REFUSED(ppe,FULL)==l0);fail_commit=false;cases++;
  u64 u0=REFUSED(ppe,UNAVAILABLE);host.ready=false;assert(mtk_ppe_native_flow_replace(ppe,block,&net,&f)==-ENODEV&&!ppe->count&&REFUSED(ppe,UNAVAILABLE)==u0+1);host.ready=true;cases++;
  wan.carrier=false;assert(mtk_ppe_native_flow_replace(ppe,block,&net,&f)==-ENODEV);wan.carrier=true;cases++;
  for(unsigned i=0;i<256;i++){build_rule(&f,&r,&d,&k,&m,&lan,&wan,0,10+i);assert(!mtk_ppe_native_flow_replace(ppe,block,&net,&f));cases++;}
  l0=REFUSED(ppe,FULL);c0=REFUSED(ppe,TABLE);f.cookie=999;committed=commits;assert(mtk_ppe_native_flow_replace(ppe,block,&net,&f)==-ENOSPC&&commits==committed&&REFUSED(ppe,FULL)==l0+1&&REFUSED(ppe,TABLE)==c0);refusal_total(ppe);
  assert(!mtk_ppe_native_flow_status(ppe,&lan,&snapshot)&&snapshot.refused==ppe->refused&&snapshot.refused_by[MTK_PPE_REFUSED_FULL]==ppe->refused_by[MTK_PPE_REFUSED_FULL]);cases++;
  assert(!mtk_ppe_native_flow_pause(ppe)&&!ppe->count&&!ppe->hw.enabled);cases++;
  assert(!mtk_ppe_native_flow_free(ppe)&&!reserved&&!hw_allocations&&!allocations&&!parent.refs&&!lan.refs&&!wan.refs);cases++;
  ppe=NULL;assert(!mtk_ppe_native_flow_create(&spec,&ppe));build_rule(&f,&r,&d,&k,&m,&lan,&wan,0,1);assert(!mtk_ppe_native_flow_replace(ppe,block,&net,&f));
  unbound_stats=true;struct flow_stats unbound={0};unsigned inv0=invalidations,engine_faults=ppe->hw.faults;assert(mtk_ppe_native_flow_stats(ppe,block,1,&unbound)==-ENOENT&&invalidations==inv0+1&&!ppe->dead&&!ppe->quarantined&&!ppe->count&&ppe->hw.faults==engine_faults&&!unbound.bytes&&ppe->retired==1);unbound_stats=false;
  assert(!mtk_ppe_native_flow_status(ppe,&lan,&snapshot)&&snapshot.retired==1);cases++;
  assert(!mtk_ppe_native_flow_replace(ppe,block,&net,&f)&&ppe->count==1);cases++;
  fail_stats=true;struct flow_stats failed_stats={0};assert(mtk_ppe_native_flow_stats(ppe,block,1,&failed_stats)==-ETIMEDOUT&&ppe->dead&&!ppe->count&&!failed_stats.bytes);fail_stats=false;cases++;
  assert(mtk_ppe_native_flow_replace(ppe,block,&net,&f)==-ENODEV);assert(!mtk_ppe_native_flow_free(ppe)&&!reserved&&!allocations);cases++;
  ppe=NULL;assert(!mtk_ppe_native_flow_create(&spec,&ppe));fail_hw_free=true;assert(mtk_ppe_native_flow_free(ppe)==-EBUSY&&ppe->quarantined&&reserved->quarantined);fail_hw_free=false;assert(mtk_ppe_native_flow_free(ppe)==-EBUSY&&hw_allocations==1);cases++;
  parent.refs--;kfree(reserved);reserved=NULL;kfree(ppe);ppe=NULL;hw_allocations=0;assert(!allocations);
  ppe=NULL;assert(!mtk_ppe_native_flow_create(&spec,&ppe));build_rule(&f,&r,&d,&k,&m,&lan,&wan,0,1);assert(!mtk_ppe_native_flow_replace(ppe,block,&net,&f));
  fail_stop=true;assert(mtk_ppe_native_flow_pause(ppe)==-ETIMEDOUT&&ppe->dead&&ppe->quarantined);cases++;
  assert(mtk_ppe_native_flow_free(ppe)<0&&reserved&&reserved->quarantined&&hw_allocations==1&&parent.refs==1);cases++;
  assert(mtk_ppe_native_flow_create(&spec,&duplicate)==-EBUSY&&!duplicate);cases++;
  /* Model-only universe reset. No production recovery/free API is provided. */
  dev_put(ppe->lan);dev_put(ppe->wan);parent.refs--;kfree(reserved);reserved=NULL;kfree(ppe);ppe=NULL;hw_allocations=0;host.selected=NULL;fail_stop=false;assert(!allocations&&!lan.refs&&!wan.refs);
 }
 assert(!leases&&!rcu_depth);printf("PASS: %u actual flow-engine/parser scenarios; both profiles, native NAT requests, leases/refs, duplicate/block/session refusal, counters, limit, pause and permanent quarantine; boundary models, no hardware\n",cases);
}
'''


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=Path,required=True);p.add_argument('--soc',choices=('mt6890','mt6990'),default='mt6890');a=p.parse_args()
    lock=json.loads((BASE/'core/flow-rule-source.lock.json').read_text())
    for n,h in lock['native'][a.soc]['files'].items():
        if hashlib.sha256((a.reference/n).read_bytes()).hexdigest()!=h:raise ValueError('native constructor source differs')
    text=(a.reference/'net/netfilter/nf_flow_table_offload.c').read_text();header=(a.reference/'include/net/flow_offload.h').read_text()
    oracle='\n'.join(api['function'](text,n) for n in ('flow_offload_mangle','flow_action_entry_next','flow_offload_eth_src','flow_offload_eth_dst','flow_offload_ipv4_snat','flow_offload_ipv4_dnat','flow_offload_l4proto','flow_offload_port_snat','flow_offload_port_dnat','flow_offload_ipv4_checksum'))
    helpers='\n'.join(api['function'](header,n) for n in ('flow_action_mixed_hw_stats_check','flow_action_first_entry_get','__flow_action_hw_stats_check','flow_action_hw_stats_check'))
    model=api['MODEL'].replace('#include <errno.h>','#include <errno.h>\n#include <stdlib.h>')
    model=model.replace('struct net_device {const u8 *dev_addr;};','struct net_device {const u8 *dev_addr;int index;struct net *ns;unsigned refs;bool running,carrier,ethernet,modem;int port,channel,count;};')
    model=re.sub(r'static struct net_device \*dev_get_by_index\([^\n]+', 'static struct net_device *dev_get_by_index(struct net *,int);\nstatic void dev_hold(struct net_device *);',model)
    model=model.replace('static void dev_put(struct net_device *d){(void)d;}','static void dev_put(struct net_device *);')
    m=ast.parse((BASE/'tests/check_mdma_path.py').read_text());decl=next(ast.literal_eval(n.value) for n in m.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='declarations' for t in n.targets))
    owned=lambda n:re.sub(r'^#include .*\n','',(BASE/'core'/n).read_text(),flags=re.M)
    definitions={}
    for n in ast.walk(ast.parse((BASE/'tests/check_ipv4_source.py').read_text())):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='write_text' and isinstance(n.func.value,ast.BinOp) and isinstance(n.func.value.right,ast.Constant) and len(n.args)==1 and isinstance(n.args[0],ast.Constant):definitions[n.func.value.right.value]=n.args[0].value
    init=api['BODY'][api['BODY'].index('static void init('):api['BODY'].index('int main(void)')]
    with tempfile.TemporaryDirectory(prefix='sc-native-flow-life-') as d:
        root=Path(d);inc=root/'include/linux';inc.mkdir(parents=True)
        for n in ('types.h','errno.h','etherdevice.h','string.h','unaligned.h'):(inc/n).write_text(definitions[n])
        (inc/'netdevice.h').write_text('')
        (inc/'mtk_ppe_mdma_path.h').write_bytes((BASE/'ccmni/mtk_ppe_mdma_path.h').read_bytes())
        for folder,names in [('mdma',('mtk_ppe_mdma_tx.h','mtk_ppe_mdma_entry.h')),('core',('mtk_ppe_profile.h','mtk_ppe_ipv4.h'))]:
            for n in names:(inc/n).write_bytes((BASE/folder/n).read_bytes())
        source=model+decl+P+'\n#include <linux/mtk_ppe_ipv4.h>\n#include <linux/mtk_ppe_mdma_path.h>\n'+helpers+owned('mtk_ppe_flow_rule.h')+owned('mtk_ppe_flow_rule.c')+owned('mtk_ppe_native_hw.h')+owned('mtk_ppe_resources.h')+owned('mtk_ppe_native_flow.h')+owned('mtk_ppe_native_flow.c')+STUBS+oracle+init+BODY
        flags=['-std=gnu11','-fno-strict-overflow','-O1','-Wall','-Wextra','-Werror','-Wno-misleading-indentation','-Wno-unused-parameter','-Wno-unused-function','-Wno-enum-conversion','-fsanitize=address,undefined','-fno-omit-frame-pointer','-I'+str(root/'include')]
        src=root/'test.c';exe=root/'test';src.write_text(source)
        subprocess.run([os.environ.get('CC','cc'),*flags,str(src),'-o',str(exe)],check=True)
        subprocess.run([str(exe)],check=True,timeout=30,env=dict(os.environ,UBSAN_OPTIONS='halt_on_error=1',ASAN_OPTIONS='detect_leaks=0:abort_on_error=1'))
        for label,before,after in [('early-refusal-uncounted',' ppe->refused++;\n ppe->refused_by[reason]++;\n mutex_unlock(&ppe->lock);\n return ret;',' mutex_unlock(&ppe->lock);\n return ret;'),('retired-uncounted','   ppe->retired++;\n',''),('unbound-entry-kills-engine','  } else if (ret == -ENOENT) {','  } else if (0) {'),('lease-lifetime',' mtk_ppe_resources_put(lease);',' /* lease omitted */'),('invalidation',' mtk_ppe_native_hw_invalidate(&ppe->hw, entry->engine, entry->index);',' /* invalidation omitted */'),('quarantine','int drain = mtk_ppe_resources_quarantine(ppe->resources);','int drain = 0;')]:
            if before not in source:raise ValueError('engine mutation context differs')
            src.write_text(source.replace(before,after,1))
            subprocess.run([os.environ.get('CC','cc'),*flags,str(src),'-o',str(exe)],check=True)
            r=subprocess.run([str(exe)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30,env=dict(os.environ,UBSAN_OPTIONS='halt_on_error=1',ASAN_OPTIONS='detect_leaks=0:abort_on_error=1'))
            if not r.returncode:raise ValueError('flow-engine mutation survived: '+label)
        print('PASS: early-refusal count, retired count, unbound-entry engine kill, lost lease lifetime, omitted invalidation and omitted quarantine mutations rejected')



if __name__=='__main__':main()
