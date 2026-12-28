#!/usr/bin/env python3
"""Exercise native match/dissector/action producers against the frozen PPE parser.

Native functions and type declarations are read from pinned private references.
Netdev lookup/lifetime, LWT and packet/hardware boundaries are explicit models.
No kernel payload, flowtable, netdev or device is changed.
"""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
BASE=Path(__file__).resolve().parents[1]
API=runpy.run_path(str(BASE/'tests/check_flow_rule.py'))
sha=lambda raw:hashlib.sha256(raw).hexdigest()


def once(text,old,new):
    if text.count(old)!=1:raise ValueError('native match model context differs')
    return text.replace(old,new,1)


def declaration(text,kind,name):
    start=text.index(kind+' '+name+' {');end=text.index('\n};',start)+3
    # nf_flow_key has an alignment attribute before the terminator.
    if name=='nf_flow_key':end=text.index('; /* Ensure',start)+1
    return text[start:end]


def source(reference,soc):
    lock=json.loads((BASE/'core/flow-rule-source.lock.json').read_text())
    extra=json.loads((BASE/'tests/native-match-source.lock.json').read_text())
    for n,h in {**lock['native'][soc]['files'],**extra['native'][soc]}.items():
        if sha((reference/n).read_bytes())!=h:raise ValueError('native match input differs: '+n)
    for n,h in lock['owned'].items():
        if sha((BASE/'core'/n).read_bytes())!=h:raise ValueError('owned parser differs')
    text=(reference/'net/netfilter/nf_flow_table_offload.c').read_text();header=(reference/'include/net/flow_offload.h').read_text();dissector=(reference/'include/net/flow_dissector.h').read_text();nfheader=(reference/'include/net/netfilter/nf_flow_table.h').read_text()
    model=API['MODEL'].replace('typedef uint8_t u8;','#define ETH_ALEN 6\n#undef AF_INET6\n#define AF_INET6 10\ntypedef uint8_t u8;',1)
    # Native route construction uses htons() in case labels. The kernel provides
    # a constant-expression byteorder macro; glibc's function at -O1 does not.
    # Keep this explicit host boundary constant-capable without changing any
    # native constructor or the parser under test.
    model=once(model,'#include <errno.h>','''#include <errno.h>
#undef htons
#if __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
#define htons(value) __builtin_bswap16((uint16_t)(value))
#elif __BYTE_ORDER__ == __ORDER_BIG_ENDIAN__
#define htons(value) ((uint16_t)(value))
#else
#error Unsupported test host byte order
#endif''')
    model=once(model,'enum {FLOW_OFFLOAD_XMIT_DIRECT,FLOW_OFFLOAD_XMIT_NEIGH};',declaration(nfheader,'enum','flow_offload_xmit_type'))
    model=re.sub(r'enum \{FLOW_DISSECTOR_KEY_META,.*?\};',lambda _:declaration(dissector,'enum','flow_dissector_key_id'),model,count=1)
    model=once(model,'enum {FLOW_ACTION_MANGLE,FLOW_ACTION_CSUM,FLOW_ACTION_REDIRECT,FLOW_ACTION_VLAN_PUSH};',declaration(header,'enum','flow_action_id'))
    model=once(model,'enum {FLOW_ACT_MANGLE_HDR_TYPE_ETH,FLOW_ACT_MANGLE_HDR_TYPE_IP4,FLOW_ACT_MANGLE_HDR_TYPE_TCP,FLOW_ACT_MANGLE_HDR_TYPE_UDP};',declaration(header,'enum','flow_action_mangle_base'))
    model=once(model,'#define flow_action_mangle_base dummy_mangle_enum\nenum dummy_mangle_enum { DUMMY=0 };','')
    names=['meta','control','basic','ipv4_addrs','ports','tcp']
    for n in names:
        model=re.sub(r'struct flow_dissector_key_'+n+r' \{[^\n]*\};',lambda _,n=n:declaration(dissector,'struct','flow_dissector_key_'+n),model,count=1)
    additions='\n'.join(declaration(dissector,'struct','flow_dissector_key_'+n) for n in ['vlan','ipv6_addrs','keyid'])
    key=declaration(nfheader,'struct','nf_flow_key').replace('struct nf_flow_key {','struct keys {',1)
    key=re.sub(r'struct flow_dissector_key_ports\s+tp;',r'union { struct flow_dissector_key_ports tp; struct flow_dissector_key_ports ports; };',key,count=1)
    model=re.sub(r'struct keys \{[^\n]*\};',lambda _: '#define BITS_PER_LONG 64\n#define __aligned(n) __attribute__((aligned(n)))\n'+additions+'\n'+key,model,count=1)
    model=once(model,'struct flow_dissector {u64 used_keys;};',declaration(dissector,'struct','flow_dissector')+'\n#define nf_flow_key keys\n'+declaration(nfheader,'struct','nf_flow_match'))
    model=re.sub(r'struct flow_offload_tuple \{[^\n]*\};',lambda _:'#define NF_FLOW_TABLE_ENCAP_MAX 2\n'+declaration(nfheader,'struct','flow_offload_tuple'),model,count=1)
    model=once(model,'struct dst_entry {int unused;};','struct dst_entry {void *lwtstate;};\nstruct ip_tunnel_info {unsigned mode;};\nstatic struct ip_tunnel_info *lwt_tun_info(struct dst_entry *d){return d->lwtstate;}')
    model=once(model,'struct flow_offload {struct {struct flow_offload_tuple tuple;} tuplehash[2];};','struct flow_offload {struct {struct flow_offload_tuple tuple;} tuplehash[2];unsigned long flags;};')
    model=once(model,'u32 csum_flags;};','u32 csum_flags;struct ip_tunnel_info *tunnel;struct {u16 vid,proto,prio;} vlan;struct {u16 sid;} pppoe;};')
    model=once(model,'struct net_device {const u8 *dev_addr;};','struct net_device {const u8 *dev_addr;int index;unsigned refs;};\nstatic struct net_device *redirect_device;')
    model=once(model,'static struct net_device *dev_get_by_index(struct net *n,int idx){(void)n;(void)idx;assert(0);return NULL;}','static unsigned dev_lookup_calls,dev_lookup_fail;\nstatic struct net_device *dev_get_by_index(struct net *n,int idx){(void)n;if(++dev_lookup_calls==dev_lookup_fail||!redirect_device||redirect_device->index!=idx)return NULL;redirect_device->refs++;return redirect_device;}')
    model=once(model,'static void dev_put(struct net_device *d){(void)d;}','static void dev_put(struct net_device *d){if(d){assert(d->refs);d->refs--;}}')
    # Use actual native NUD state/validity declarations. The previous direct-only
    # model deliberately trapped these lookups rather than exercising NEIGH.
    uapi=(reference/'include/uapi/linux/neighbour.h').read_text()
    neighbour=(reference/'include/net/neighbour.h').read_text()
    nud='\n'.join(re.findall(r'^#define NUD_\w+\s+0x[0-9a-fA-F]+[^\n]*',uapi,re.M))
    valid=re.findall(r'^#define NUD_VALID\s+[^\n]+',neighbour,re.M)
    if len(valid)!=1 or not nud:raise ValueError('native neighbour state declarations differ')
    model=once(model,'#define NUD_VALID 1',nud+'\n'+valid[0])
    model=once(model,'#define read_lock_bh(x) ((void)(x))\n#define read_unlock_bh(x) ((void)(x))',
               'static unsigned neighbour_refs,neighbour_lock_depth;\n#define read_lock_bh(x) do { (void)(x);assert(!neighbour_lock_depth++); } while(0)\n#define read_unlock_bh(x) do { (void)(x);assert(neighbour_lock_depth--==1); } while(0)')
    model=once(model,'static struct neighbour *dst_neigh_lookup(const struct dst_entry *d,const void *addr){(void)d;(void)addr;assert(0);return NULL;}',
               'static struct neighbour neighbour_value;static const struct dst_entry *neighbour_device;static __be32 neighbour_address;static bool neighbour_available;\nstatic struct neighbour *dst_neigh_lookup(const struct dst_entry *d,const void *addr){assert(d==neighbour_device&&!memcmp(addr,&neighbour_address,4));if(!neighbour_available)return NULL;neighbour_refs++;return &neighbour_value;}')
    model=once(model,'static void neigh_release(struct neighbour *n){(void)n;}',
               'static void neigh_release(struct neighbour *n){assert(n==&neighbour_value&&neighbour_refs&&!neighbour_lock_depth);neighbour_refs--;}')
    start=model.index('#define MATCH(');end=model.index('static bool flow_action_has_entries',start)
    adapters=[]
    for name,field in [('meta','meta'),('control','control'),('basic','basic'),('ipv4_addrs','ipv4_addrs'),('ports','ports'),('tcp','tcp')]:
        keyid='IPV4_ADDRS' if name=='ipv4_addrs' else name.upper()
        adapters.append('struct flow_match_%s {struct flow_dissector_key_%s *key,*mask;};\nstatic void flow_rule_match_%s(struct flow_rule *r,struct flow_match_%s *m){unsigned off=r->match.dissector->offset[FLOW_DISSECTOR_KEY_%s];assert(off+sizeof(*m->key)<=sizeof(struct keys));m->key=(void *)((u8 *)r->match.key+off);m->mask=(void *)((u8 *)r->match.mask+off);}'%(name,field,name,name,keyid))
    model=model[:start]+'\n'.join(adapters)+'\n'+model[end:]
    definitions={}
    for node in ast.walk(ast.parse((BASE/'tests/check_ipv4_source.py').read_text())):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='write_text' and isinstance(node.func.value,ast.BinOp) and isinstance(node.func.value.right,ast.Constant) and len(node.args)==1 and isinstance(node.args[0],ast.Constant):definitions[node.func.value.right.value]=node.args[0].value
    owned=lambda n:re.sub(r'^#include .*\n','',(BASE/'core'/n).read_text(),flags=re.M)
    helpers='\n'.join(API['function'](header,n) for n in ['flow_action_mixed_hw_stats_check','flow_action_first_entry_get','__flow_action_hw_stats_check','flow_action_hw_stats_check'])
    macros=[];lines=text.splitlines();index=next(i for i,s in enumerate(lines) if s.startswith('#define NF_FLOW_DISSECTOR('))
    while True:
        line=lines[index];macros.append(line);index+=1
        if not line.endswith('\\'):break
    constants='''
#define ETH_P_IPV6 0x86dd
#define ETH_P_8021Q 0x8100
#define VLAN_VID_MASK 0x0fff
#define ETH_P_PPP_SES 0x8864
#define IP_TUNNEL_INFO_TX 1
#define test_bit(n,p) (!!(*(p)&(1UL<<(n))))
#define TCP_FLAG_RST cpu_to_be32(0x00040000)
#define TCP_FLAG_FIN cpu_to_be32(0x00010000)
static void nf_flow_rule_lwt_match(struct nf_flow_match *m,struct ip_tunnel_info *t){(void)m;(void)t;assert(!"LWT is outside this direct-path model");}
'''
    oracle='\n'.join(API['function'](text,n) for n in ['nf_flow_rule_vlan_match','nf_flow_rule_match','flow_offload_mangle','flow_action_entry_next','flow_offload_eth_src','flow_offload_eth_dst','flow_offload_ipv4_snat','flow_offload_ipv4_dnat','flow_offload_l4proto','flow_offload_port_snat','flow_offload_port_dnat','flow_offload_ipv4_checksum','flow_offload_redirect','flow_offload_decap_tunnel','flow_offload_encap_tunnel','nf_flow_rule_route_common'])
    start=text.index('\nint nf_flow_rule_route_ipv4(')+1;end=text.index('\n}\n',start)+3
    oracle+='\n'+text[start:end]
    bridge='''
static int construct_match(struct flow_rule *r,struct flow_dissector *d,struct keys *k,struct keys *m,const struct flow_offload_tuple *tuple){struct nf_flow_match native={0};int ret=nf_flow_rule_match(&native,tuple,NULL);if(ret)return ret;*d=native.dissector;*k=native.key;*m=native.mask;r->match=(struct flow_match){d,k,m};return 0;}
static int construct_route(struct nf_flow_rule *nf,struct flow_offload *flow,unsigned dir){for(unsigned i=0;i<nf->rule->action.num_entries;i++)if(nf->rule->action.entries[i].id==FLOW_ACTION_REDIRECT)dev_put(nf->rule->action.entries[i].dev);memset(&nf->rule->action,0,sizeof(nf->rule->action));for(unsigned i=0;i<24;i++)nf->rule->action.entries[i].hw_stats=FLOW_ACTION_HW_STATS_DONT_CARE;return nf_flow_rule_route_ipv4(NULL,flow,dir,nf);}
'''
    body=API['BODY']
    body=once(body,'assert(mtk_ppe_flow_rule_parse(f,&r)<0);','if(mtk_ppe_flow_rule_parse(f,&r)>=0){fprintf(stderr,"unexpected native rule admission at case %u\\n",cases);__builtin_trap();}')
    start=body.index(' memset(r,0,sizeof(*r));');end=body.index('\n}\nint main',start)
    body=body[:start]+''' memset(r,0,sizeof(*r));memset(d,0,sizeof(*d));memset(k,0,sizeof(*k));memset(m,0,sizeof(*m));
 for(unsigned n=0;n<24;n++)r->action.entries[n].hw_stats=FLOW_ACTION_HW_STATS_DONT_CARE;
 r->match=(struct flow_match){d,k,m};*f=(struct flow_cls_offload){.command=FLOW_CLS_REPLACE,.cookie=1,.rule=r};'''+body[end:]
    body=once(body,'struct net_device dest={0};','struct net_device dest={.index=91};redirect_device=&dest;')
    body=once(body,'k.ipv4.src=t->src_v4.s_addr;k.ipv4.dst=t->dst_v4.s_addr;k.ports.src=t->src_port;k.ports.dst=t->dst_port;','t->l3proto=AF_INET;t->iifidx=17;t->out.hw_ifidx=dest.index;assert(!construct_match(&r,&d,&k,&m,t));')
    start=body.index('  assert(!flow_offload_eth_src(');end=body.index('\n  if(!(n&1))',start)
    body=body[:start]+'''  flow.flags=((nat&1)?(1UL<<NF_FLOW_SNAT):0)|((nat&2)?(1UL<<NF_FLOW_DNAT):0);assert(!construct_route(&nf,&flow,dir));
  struct flow_action_entry *redirect=&r.action.entries[r.action.num_entries-1];assert(redirect->id==FLOW_ACTION_REDIRECT&&redirect->dev==&dest&&dest.refs==1);'''+body[end:]
    negatives='''
   struct flow_offload_tuple native_tuple=*t;
   t->l3proto=AF_INET6;assert(!construct_match(&r,&d,&k,&m,t));reject(&f);*t=native_tuple;
   t->l4proto=IPPROTO_UDP;assert(!construct_match(&r,&d,&k,&m,t));reject(&f);*t=native_tuple;
   t->l4proto=IPPROTO_GRE;assert(!construct_match(&r,&d,&k,&m,t));reject(&f);*t=native_tuple;
   t->l4proto=99;assert(construct_match(&r,&d,&k,&m,t)==-EOPNOTSUPP);cases++;*t=native_tuple;
   t->l3proto=99;assert(construct_match(&r,&d,&k,&m,t)==-EOPNOTSUPP);cases++;*t=native_tuple;
   for(unsigned tags=1;tags<=2;tags++){t->encap_num=tags;for(unsigned j=0;j<tags;j++){t->encap[j].id=7+j;t->encap[j].proto=htons(ETH_P_8021Q);}assert(!construct_match(&r,&d,&k,&m,t));assert(!construct_route(&nf,&flow,dir));reject(&f);*t=native_tuple;}
   struct flow_offload_tuple *other=&flow.tuplehash[!dir].tuple,other_saved=*other;
   for(unsigned tags=1;tags<=2;tags++){other->encap_num=tags;for(unsigned j=0;j<tags;j++){other->encap[j].id=11+j;other->encap[j].proto=htons(ETH_P_8021Q);}assert(!construct_match(&r,&d,&k,&m,t));assert(!construct_route(&nf,&flow,dir));reject(&f);*other=other_saved;}
   for(int idx=-1;idx<=0;idx++){t->iifidx=idx;assert(!construct_match(&r,&d,&k,&m,t));reject(&f);*t=native_tuple;}
   assert(!construct_match(&r,&d,&k,&m,t));assert(!construct_route(&nf,&flow,dir));
'''
    body=once(body,'  if(n==0){','  if(n==0){'+negatives)
    body=once(body,'\n }\n printf(', '\n  dev_put(&dest);assert(!dest.refs);redirect_device=NULL;\n }\n printf(')
    body=body.replace('actual native-constructor/parser scenarios','actual native match/dissector/action/parser scenarios')
    body=once(body,'int main(void){','static unsigned check_neighbour_routes(void);\nint main(void){')
    body=once(body,' printf(', ' printf("PASS NEIGH: %u native neighbour-route/parser cases; lookup/locking/reference boundaries modeled\\n",check_neighbour_routes());\n printf(')
    body+='\n'+(BASE/'tests/native-neighbour-cases.inc').read_text()
    result=model+'\n#include <linux/mtk_ppe_ipv4.h>\n'+constants+'\n'+declaration(nfheader,'enum','nf_flow_flags')+'\n'+'\n'.join(macros)+'\n'+helpers+owned('mtk_ppe_flow_rule.h')+owned('mtk_ppe_flow_rule.c')+oracle+bridge+body
    return result,definitions,lock,extra


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=Path,required=True);p.add_argument('--soc',choices=['mt6890','mt6990'],required=True);p.add_argument('--out',type=Path);a=p.parse_args()
    if a.out and a.out.exists():raise ValueError('native match receipt exists')
    code,definitions,lock,extra=source(a.reference,a.soc)
    mutations=[('ingress-mask','mask->meta.ingress_ifindex = 0xffffffff;','mask->meta.ingress_ifindex = 0xffff;'),('TCP-key','match->dissector.used_keys |= BIT_ULL(FLOW_DISSECTOR_KEY_TCP);','match->dissector.used_keys |= 0;'),('dissector-offset','offsetof(struct nf_flow_key, __field)','0'),('redirect-index','ifindex = this_tuple->out.hw_ifidx;','ifindex = -1;'),('VLAN-pop','if (tuple->in_vlan_ingress & BIT(i))','if (true)'),('unresolved-neighbour','if (!(nud_state & NUD_VALID))','if (!(nud_state & (NUD_VALID | NUD_INCOMPLETE)))'),('neighbour-release','\t\tneigh_release(n);','\t\tif (nud_state & NUD_VALID) neigh_release(n);'),('neighbour-destination','daddr = &other_tuple->src_v4;','daddr = dir ? &this_tuple->src_v4 : &other_tuple->src_v4;')]
    with tempfile.TemporaryDirectory(prefix='sc-native-match-') as tmp:
        root=Path(tmp);inc=root/'include/linux';inc.mkdir(parents=True)
        for n in ['types.h','errno.h','etherdevice.h','string.h','unaligned.h','mtk_ppe_mdma_path.h']:(inc/n).write_text(definitions[n])
        for folder,names in [('mdma',['mtk_ppe_mdma_tx.h','mtk_ppe_mdma_entry.h']),('core',['mtk_ppe_profile.h','mtk_ppe_ipv4.h'])]:
            for n in names:(inc/n).write_bytes((BASE/folder/n).read_bytes())
        flags=['-std=gnu11','-fno-strict-overflow','-O1','-Wall','-Wextra','-Werror','-Wno-misleading-indentation','-Wno-unused-parameter','-Wno-enum-conversion','-fsanitize=address,undefined','-fno-omit-frame-pointer','-I'+str(root/'include')]
        for index,variant in enumerate([code]+[once(code,old,new) for _,old,new in mutations]):
            src=root/'test.c';exe=root/'test';src.write_text(variant);subprocess.run([os.environ.get('CC','cc'),*flags,str(src),'-o',str(exe)],check=True)
            result=subprocess.run([str(exe)],capture_output=True,text=True,timeout=30,env=dict(os.environ,UBSAN_OPTIONS='halt_on_error=1',ASAN_OPTIONS='detect_leaks=0:abort_on_error=1'))
            if index:
                if result.returncode==0:raise ValueError('native producer mutation admitted: '+mutations[index-1][0])
            else:
                if result.returncode:raise ValueError(result.stderr)
                print(result.stdout.strip());count=int(re.search(r'PASS: (\d+)',result.stdout)[1]);neighbours=int(re.search(r'PASS NEIGH: (\d+)',result.stdout)[1])
    report={'version':2,'soc':a.soc,'scope':'Actual pinned native direct and neighbour match/dissector/IPv4 TCP NAT action/redirect construction into the unchanged PPE request parser; explicit lookup/locking/lifetime boundaries, no packets/MMIO/hardware','cases':count,'native-neighbour-route-cases':neighbours,'native-NUD-declarations-used':True,'native-key-enum-and-key-tuple-declarations':True,'actual-native-match-constructor':True,'actual-native-NAT-and-redirect-constructors':True,'native-dissector-offsets-used-by-field-adapters':True,'mutations-rejected':[x[0] for x in mutations],'native-inputs':{**lock['native'][a.soc]['files'],**extra['native'][a.soc]},'owned-parser':lock['owned'],'sanitizers':True,'hardware-qualified':False,'frozen-cohorts-changed':False}
    if a.out:a.out.write_text(json.dumps(report,indent=2)+'\n')
    print('PASS native match-producer mutations; no hardware operation')


if __name__=='__main__':main()
