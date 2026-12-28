#!/usr/bin/env python3
"""Test the actual owned parser against pinned native nftables action constructors."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
BASE=Path(__file__).resolve().parents[1]



def function(text,name):
    match=re.search(r'\b'+re.escape(name)+r'\([^;]*?\)\s*\{',text,re.S)
    if not match:raise ValueError('native constructor absent: '+name)
    start=text.rfind('\nstatic ',0,match.start())+1
    if not text[start:].startswith('static '):raise ValueError('native constructor linkage differs')
    pos=text.index('{',match.start());level=1;end=pos+1
    while level:
        level+=(text[end]=='{')-(text[end]=='}');end+=1
    return text[start:end]


MODEL=r'''
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <arpa/inet.h>
#include <errno.h>
typedef uint8_t u8;typedef uint16_t u16;typedef uint32_t u32;typedef uint64_t u64;
typedef u16 __be16;typedef u32 __be32;
#define __force
#define BIT(n) (1U<<(n))
#define BIT_ULL(n) (1ULL<<(n))
#define cpu_to_be16(x) htons(x)
#define cpu_to_be32(x) htonl(x)
#define be16_to_cpu(x) ntohs(x)
#define be32_to_cpu(x) ntohl(x)
#define unlikely(x) (x)
#define WARN_ON(x) assert(!(x))
#define WARN_ON_ONCE(x) assert(!(x))
#define NL_SET_ERR_MSG_MOD(e,s) ((void)(e))
#define ether_addr_copy(a,b) memcpy(a,b,6)
#define NF_FLOW_RULE_ACTION_MAX 24
#define FLOW_OFFLOAD_DIR_ORIGINAL 0
#define FLOW_OFFLOAD_DIR_REPLY 1
enum flow_offload_tuple_dir { DIR0=0,DIR1=1 };
enum {FLOW_OFFLOAD_XMIT_DIRECT,FLOW_OFFLOAD_XMIT_NEIGH};
enum {FLOW_DISSECTOR_KEY_META,FLOW_DISSECTOR_KEY_CONTROL,FLOW_DISSECTOR_KEY_BASIC,FLOW_DISSECTOR_KEY_IPV4_ADDRS,FLOW_DISSECTOR_KEY_PORTS,FLOW_DISSECTOR_KEY_TCP,FLOW_DISSECTOR_KEY_VLAN};
enum {FLOW_ACT_MANGLE_HDR_TYPE_ETH,FLOW_ACT_MANGLE_HDR_TYPE_IP4,FLOW_ACT_MANGLE_HDR_TYPE_TCP,FLOW_ACT_MANGLE_HDR_TYPE_UDP};
#define flow_action_mangle_base dummy_mangle_enum
enum dummy_mangle_enum { DUMMY=0 };
enum {FLOW_ACTION_MANGLE,FLOW_ACTION_CSUM,FLOW_ACTION_REDIRECT,FLOW_ACTION_VLAN_PUSH};
enum {FLOW_CLS_REPLACE,FLOW_CLS_DESTROY,FLOW_CLS_STATS};
enum flow_action_hw_stats_bit {FLOW_ACTION_HW_STATS_IMMEDIATE_BIT,FLOW_ACTION_HW_STATS_DELAYED_BIT,FLOW_ACTION_HW_STATS_DISABLED_BIT};
#define FLOW_ACTION_HW_STATS_ANY 3
#define FLOW_ACTION_HW_STATS_DELAYED 2
#define FLOW_ACTION_HW_STATS_IMMEDIATE 1
#define FLOW_ACTION_HW_STATS_DONT_CARE 7
#define TCA_CSUM_UPDATE_FLAG_IPV4HDR 1
#define TCA_CSUM_UPDATE_FLAG_TCP 2
#define TCA_CSUM_UPDATE_FLAG_UDP 4
struct iphdr {u8 prefix[12];__be32 saddr,daddr;};
struct net {int unused;};struct dst_entry {int unused;};
struct net_device {const u8 *dev_addr;};
struct neighbour {int lock;u8 nud_state;u8 ha[6];};
#define NUD_VALID 1
#define read_lock_bh(x) ((void)(x))
#define read_unlock_bh(x) ((void)(x))
static struct net_device *dev_get_by_index(struct net *n,int idx){(void)n;(void)idx;assert(0);return NULL;}
static void dev_put(struct net_device *d){(void)d;}
static struct neighbour *dst_neigh_lookup(const struct dst_entry *d,const void *addr){(void)d;(void)addr;assert(0);return NULL;}
static void neigh_release(struct neighbour *n){(void)n;}
struct flow_dissector_key_meta {int ingress_ifindex;u16 ingress_iftype;u8 l2_miss;};
struct flow_dissector_key_control {u16 thoff,addr_type;u32 flags;};
struct flow_dissector_key_basic {__be16 n_proto;u8 ip_proto,padding;};
struct flow_dissector_key_ipv4_addrs {__be32 src,dst;};
struct flow_dissector_key_ports {__be16 src,dst;};
struct flow_dissector_key_tcp {__be16 flags;};
struct keys {struct flow_dissector_key_meta meta;struct flow_dissector_key_control control;struct flow_dissector_key_basic basic;struct flow_dissector_key_ipv4_addrs ipv4;struct flow_dissector_key_ports ports;struct flow_dissector_key_tcp tcp;};
struct flow_dissector {u64 used_keys;};
struct flow_match {struct flow_dissector *dissector;void *key,*mask;};
struct flow_action_entry {int id;u8 hw_stats;struct {int htype;u32 offset,mask,val;} mangle;struct net_device *dev;u32 csum_flags;};
struct flow_action {unsigned int num_entries;struct flow_action_entry entries[32];};
struct flow_rule {struct flow_match match;struct flow_action action;};
struct netlink_ext_ack {int unused;};
struct flow_cls_offload {struct {u32 chain_index;struct netlink_ext_ack *extack;} common;int command;bool use_act_stats;unsigned long cookie;struct flow_rule *rule;u32 classid;};
#define flow_action_for_each(i,a,act) for(i=0;(unsigned)i<(act)->num_entries&&((a)=&(act)->entries[i],1);i++)
#define MATCH(type,field) struct flow_match_##type {struct flow_dissector_key_##field *key,*mask;};\
 static void flow_rule_match_##type(struct flow_rule *r,struct flow_match_##type *m){m->key=&((struct keys*)r->match.key)->field;m->mask=&((struct keys*)r->match.mask)->field;}
/* Explicit native field adapters; no tuple, action or endian logic is modeled. */
struct flow_match_ipv4_addrs {struct flow_dissector_key_ipv4_addrs *key,*mask;};
static void flow_rule_match_ipv4_addrs(struct flow_rule *r,struct flow_match_ipv4_addrs *m){m->key=&((struct keys*)r->match.key)->ipv4;m->mask=&((struct keys*)r->match.mask)->ipv4;}
#define MATCH_OTHER(type) struct flow_match_##type {struct flow_dissector_key_##type *key,*mask;};\
 static void flow_rule_match_##type(struct flow_rule *r,struct flow_match_##type *m){m->key=&((struct keys*)r->match.key)->type;m->mask=&((struct keys*)r->match.mask)->type;}
MATCH_OTHER(meta) MATCH_OTHER(control) MATCH_OTHER(basic) MATCH_OTHER(ports) MATCH_OTHER(tcp)
static bool flow_action_has_entries(const struct flow_action *a){return a->num_entries;}
static bool flow_offload_has_one_action(const struct flow_action *a){return a->num_entries==1;}
struct flow_offload_tuple {int xmit_type,iifidx;struct {u8 h_source[6],h_dest[6];} out;struct in_addr src_v4,dst_v4;__be16 src_port,dst_port;u8 l4proto;const struct dst_entry *dst_cache;};
struct flow_offload {struct {struct flow_offload_tuple tuple;} tuplehash[2];};
struct nf_flow_rule {struct flow_rule *rule;};
'''
BODY=r'''
static unsigned cases;
static void reject(struct flow_cls_offload *f){struct mtk_ppe_flow_request r,w;memset(&r,0xa5,sizeof(r));memcpy(&w,&r,sizeof(w));assert(mtk_ppe_flow_rule_parse(f,&r)<0);assert(!memcmp(&r,&w,sizeof(r)));cases++;}
static void init(struct flow_cls_offload *f,struct flow_rule *r,struct flow_dissector *d,struct keys *k,struct keys *m){
 memset(r,0,sizeof(*r));memset(k,0,sizeof(*k));memset(m,0,sizeof(*m));
 for(unsigned n=0;n<24;n++)r->action.entries[n].hw_stats=FLOW_ACTION_HW_STATS_DONT_CARE;
 d->used_keys=(1U<<6)-1;r->match=(struct flow_match){d,k,m};
 *f=(struct flow_cls_offload){.command=FLOW_CLS_REPLACE,.cookie=1,.rule=r};
 k->meta.ingress_ifindex=17;m->meta.ingress_ifindex=-1;k->control.addr_type=FLOW_DISSECTOR_KEY_IPV4_ADDRS;m->control.addr_type=0xffff;
 k->basic.n_proto=htons(0x800);k->basic.ip_proto=IPPROTO_TCP;m->basic.n_proto=htons(0xffff);m->basic.ip_proto=0xff;
 m->ipv4.src=m->ipv4.dst=htonl(0xffffffff);m->ports.src=m->ports.dst=htons(0xffff);m->tcp.flags=htons(5);
}
int main(void){
 for(unsigned n=0;n<1024;n++)for(unsigned nat=0;nat<4;nat++)for(unsigned dir=0;dir<2;dir++){
  struct flow_offload flow={0};struct flow_rule r;struct flow_cls_offload f;struct flow_dissector d;struct keys k,m;struct nf_flow_rule nf={.rule=&r};struct mtk_ppe_flow_request out;
  struct net_device dest={0};init(&f,&r,&d,&k,&m);
  struct flow_offload_tuple *o=&flow.tuplehash[0].tuple,*p=&flow.tuplehash[1].tuple,*t=&flow.tuplehash[dir].tuple;
  o->src_v4.s_addr=htonl(0x0a000001+n);o->dst_v4.s_addr=htonl(0xc0000201+n);o->src_port=htons(1025+n);o->dst_port=htons(443);
  p->src_v4.s_addr=nat&2?htonl(0xc6336401+n):o->dst_v4.s_addr;p->dst_v4.s_addr=nat&1?htonl(0xcb007101+n):o->src_v4.s_addr;
  p->src_port=nat&2?htons(8443):o->dst_port;p->dst_port=nat&1?htons(40000+n):o->src_port;
  o->l4proto=p->l4proto=IPPROTO_TCP;o->xmit_type=p->xmit_type=FLOW_OFFLOAD_XMIT_DIRECT;
  for(unsigned z=0;z<6;z++){t->out.h_source[z]=(u8)(n+z+10);t->out.h_dest[z]=(u8)(n+z+20);}t->out.h_source[0]=2;t->out.h_dest[0]=6;
  k.ipv4.src=t->src_v4.s_addr;k.ipv4.dst=t->dst_v4.s_addr;k.ports.src=t->src_port;k.ports.dst=t->dst_port;
  assert(!flow_offload_eth_src(NULL,&flow,dir,&nf));assert(!flow_offload_eth_dst(NULL,&flow,dir,&nf));
  if(nat&1){assert(!flow_offload_ipv4_snat(NULL,&flow,dir,&nf));assert(!flow_offload_port_snat(NULL,&flow,dir,&nf));}
  if(nat&2){assert(!flow_offload_ipv4_dnat(NULL,&flow,dir,&nf));assert(!flow_offload_port_dnat(NULL,&flow,dir,&nf));}
  if(nat)assert(!flow_offload_ipv4_checksum(NULL,&flow,&nf));
  struct flow_action_entry *redirect=flow_action_entry_next(&nf);assert(redirect);redirect->id=FLOW_ACTION_REDIRECT;redirect->dev=&dest;
  if(!(n&1))for(unsigned i=0;i<r.action.num_entries;i++)r.action.entries[i].hw_stats=FLOW_ACTION_HW_STATS_DELAYED;
  assert(!mtk_ppe_flow_rule_parse(&f,&out));assert(out.redirect==&dest&&out.ingress_ifindex==17);
  assert(out.ipv4.original.src==ntohl(t->src_v4.s_addr)&&out.ipv4.original.dst==ntohl(t->dst_v4.s_addr));assert(out.ipv4.original.sport==ntohs(t->src_port)&&out.ipv4.original.dport==ntohs(t->dst_port));
  __be32 src=dir?((nat&2)?o->dst_v4.s_addr:p->src_v4.s_addr):((nat&1)?p->dst_v4.s_addr:o->src_v4.s_addr);
  __be32 dst=dir?((nat&1)?o->src_v4.s_addr:p->dst_v4.s_addr):((nat&2)?p->src_v4.s_addr:o->dst_v4.s_addr);
  __be16 sport=dir?((nat&2)?o->dst_port:p->src_port):((nat&1)?p->dst_port:o->src_port);
  __be16 dport=dir?((nat&1)?o->src_port:p->dst_port):((nat&2)?p->src_port:o->dst_port);
  assert(out.ipv4.translated.src==ntohl(src)&&out.ipv4.translated.dst==ntohl(dst)&&out.ipv4.translated.sport==ntohs(sport)&&out.ipv4.translated.dport==ntohs(dport));
  assert(!memcmp(out.ipv4.source_mac,t->out.h_source,6)&&!memcmp(out.ipv4.dest_mac,t->out.h_dest,6));assert(out.ipv4.channel==-1&&out.ipv4.vlan==-1&&!out.ipv4.ingress_port&&!out.ipv4.egress_port);cases++;
  if(n==0){
   u64 old=d.used_keys;for(unsigned bit=0;bit<32;bit++){d.used_keys=old^(1ULL<<bit);reject(&f);}d.used_keys=old;
   m.meta.ingress_ifindex=0;reject(&f);m.meta.ingress_ifindex=-1;m.meta.ingress_iftype=1;reject(&f);m.meta.ingress_iftype=0;
   m.control.flags=1;reject(&f);m.control.flags=0;m.ipv4.src=htonl(0xffffff00);reject(&f);m.ipv4.src=htonl(0xffffffff);
   k.basic.ip_proto=IPPROTO_UDP;reject(&f);k.basic.ip_proto=IPPROTO_TCP;k.tcp.flags=htons(1);reject(&f);k.tcp.flags=0;
   unsigned count=r.action.num_entries;r.action.num_entries=0;reject(&f);r.action.num_entries=25;reject(&f);r.action.num_entries=count;
   struct flow_action_entry saved=r.action.entries[0];r.action.entries[0].mangle.mask=0x101;reject(&f);r.action.entries[0]=saved;
   r.action.entries[0].mangle.offset=12;reject(&f);r.action.entries[0]=saved;
   r.action.entries[0].id=FLOW_ACTION_VLAN_PUSH;reject(&f);r.action.entries[0]=saved;
   for(unsigned i=0;i<count;i++)r.action.entries[i].hw_stats=FLOW_ACTION_HW_STATS_IMMEDIATE;reject(&f);for(unsigned i=0;i<count;i++)r.action.entries[i].hw_stats=FLOW_ACTION_HW_STATS_DONT_CARE;
   redirect->dev=NULL;reject(&f);redirect->dev=&dest;
   f.common.chain_index=1;reject(&f);f.common.chain_index=0;
   f.use_act_stats=true;reject(&f);f.use_act_stats=false;f.command=FLOW_CLS_DESTROY;reject(&f);f.command=FLOW_CLS_REPLACE;
   if(nat){struct flow_action_entry *cs=&r.action.entries[count-2];u32 flags=cs->csum_flags;assert(cs->id==FLOW_ACTION_CSUM);cs->csum_flags=0;reject(&f);cs->csum_flags=flags;}
  }
 }
 printf("PASS: %u actual native-constructor/parser scenarios; all NAT directions, byte order, exact masks, checksum/stats policy, unsupported refusal and unchanged failed output; no hardware\n",cases);
}
'''


def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--reference',type=Path,required=True);a.add_argument('--soc',choices=('mt6890','mt6990'),default='mt6890');args=a.parse_args()
    lock=json.loads((BASE/'core/flow-rule-source.lock.json').read_text())
    for name,h in lock['owned'].items():
        if hashlib.sha256((BASE/'core'/name).read_bytes()).hexdigest()!=h:raise ValueError('owned parser source differs')
    for name,h in lock['native'][args.soc]['files'].items():
        if hashlib.sha256((args.reference/name).read_bytes()).hexdigest()!=h:raise ValueError('native constructor source differs')
    text=(args.reference/'net/netfilter/nf_flow_table_offload.c').read_text();header=(args.reference/'include/net/flow_offload.h').read_text()
    names=('flow_offload_mangle','flow_action_entry_next','flow_offload_eth_src','flow_offload_eth_dst','flow_offload_ipv4_snat','flow_offload_ipv4_dnat','flow_offload_l4proto','flow_offload_port_snat','flow_offload_port_dnat','flow_offload_ipv4_checksum')
    oracle='\n'.join(function(text,n) for n in names)
    helpers='\n'.join(function(header,n) for n in ('flow_action_mixed_hw_stats_check','flow_action_first_entry_get','__flow_action_hw_stats_check','flow_action_hw_stats_check'))
    definitions={}
    for node in ast.walk(ast.parse((BASE/'tests/check_ipv4_source.py').read_text())):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='write_text' and isinstance(node.func.value,ast.BinOp) and isinstance(node.func.value.right,ast.Constant) and len(node.args)==1 and isinstance(node.args[0],ast.Constant):definitions[node.func.value.right.value]=node.args[0].value
    owned=lambda n:re.sub(r'^#include .*\n','',(BASE/'core'/n).read_text(),flags=re.M)
    with tempfile.TemporaryDirectory(prefix='sc-native-flow-') as d:
        root=Path(d);inc=root/'include/linux';inc.mkdir(parents=True)
        for n in ('types.h','errno.h','etherdevice.h','string.h','unaligned.h','mtk_ppe_mdma_path.h'):(inc/n).write_text(definitions[n])
        for folder,names in [('mdma',('mtk_ppe_mdma_tx.h','mtk_ppe_mdma_entry.h')),('core',('mtk_ppe_profile.h','mtk_ppe_ipv4.h'))]:
            for n in names:(inc/n).write_bytes((BASE/folder/n).read_bytes())
        source=MODEL+'\n#include <linux/mtk_ppe_ipv4.h>\n'+helpers+owned('mtk_ppe_flow_rule.h')+owned('mtk_ppe_flow_rule.c')+oracle+BODY
        # Match the kernel's defined wrapping semantics for the upstream u16-to-int
        # Ethernet shift; sanitizers still halt on every remaining diagnostic.
        flags=['-std=gnu11','-fno-strict-overflow','-O1','-Wall','-Wextra','-Werror','-Wno-misleading-indentation','-Wno-unused-parameter','-Wno-enum-conversion','-fsanitize=address,undefined','-fno-omit-frame-pointer','-I'+str(root/'include')]
        src=root/'test.c';exe=root/'test';src.write_text(source)
        subprocess.run([os.environ.get('CC','cc'),*flags,str(src),'-o',str(exe)],check=True)
        subprocess.run([str(exe)],check=True,timeout=30,env=dict(os.environ,UBSAN_OPTIONS='halt_on_error=1',ASAN_OPTIONS='detect_leaks=0:abort_on_error=1'))
        for label,before,after in [('mask',"meta.mask->ingress_ifindex != -1",'false'),('endian','be32_to_cpu((__force __be32)value)','value'),('stats-bit','FLOW_ACTION_HW_STATS_DELAYED_BIT))','FLOW_ACTION_HW_STATS_DELAYED))')]:
            if before not in source:raise ValueError('mutation source differs')
            src.write_text(source.replace(before,after));subprocess.run([os.environ.get('CC','cc'),*flags,str(src),'-o',str(exe)],check=True)
            p=subprocess.run([str(exe)],env=dict(os.environ,UBSAN_OPTIONS='halt_on_error=1',ASAN_OPTIONS='detect_leaks=0:abort_on_error=1'),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
            if not p.returncode:raise ValueError('parser mutation survived: '+label)
    print('PASS: permissive-mask, NAT endian and hw-stats-bit mutations rejected')


if __name__=='__main__':main()
