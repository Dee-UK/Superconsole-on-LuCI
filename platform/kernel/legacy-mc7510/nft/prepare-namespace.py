#!/usr/bin/env python3
"""Prepare bounded module-owned nft state; never describe a replacement kernel."""
import argparse
import hashlib
import json
from pathlib import Path
import re

BASE=Path(__file__).resolve().parent
COUNTS={'net/netfilter/nf_tables_api.c':99,'net/netfilter/nf_tables_core.c':1,
    'net/netfilter/nf_tables_offload.c':7,'net/netfilter/nft_chain_filter.c':3,
    'net/netfilter/nft_dynset.c':1,'include/net/netfilter/nf_tables.h':2}
PATHS=set(COUNTS)|{'include/net/net_namespace.h','include/net/netns/generic.h'}
sha=lambda raw:hashlib.sha256(raw).hexdigest()


def replace(text,before,after):
    if text.count(before)!=1:raise ValueError('native namespace anchor differs: '+before)
    return text.replace(before,after)


def transform(texts):
    if set(texts)!=PATHS or any('sc_nft_pernet' in s for s in texts.values()):
        raise ValueError('incomplete or conflicting native namespace sources')
    result=dict(texts)
    for name,count in COUNTS.items():
        s,hits=re.subn(r'(\b[A-Za-z_]\w*(?:(?:->|\.)\w+)*)->nft\.',
            lambda m:'sc_nft_pernet('+m[1]+')->',texts[name])
        if hits!=count or '->nft.' in s:raise ValueError('namespace migration count differs: '+name)
        if name.endswith('nf_tables.h'):
            s=replace(s,'struct module;\n','struct module;\n\nstruct net;\nstruct netns_nftables;\nstruct netns_nftables *sc_nft_pernet(const struct net *net);\n')
        if name.endswith('nf_tables_api.c'):
            s=replace(s,'#include <net/net_namespace.h>\n','#include <net/net_namespace.h>\n#include <net/netns/generic.h>\n')
            s=replace(s,'static LIST_HEAD(nf_tables_expressions);',
'''/* Module-owned state: the retained host has no embedded nftables state. */
static unsigned int sc_nft_net_id;
struct netns_nftables *sc_nft_pernet(const struct net *net)
{
	return net_generic(net, sc_nft_net_id);
}
EXPORT_SYMBOL_GPL(sc_nft_pernet);

static LIST_HEAD(nf_tables_expressions);''')
            anchor='static struct pernet_operations nf_tables_net_ops = {\n'
            s=replace(s,anchor,anchor+'\t.id\t\t= &sc_nft_net_id,\n\t.size\t\t= sizeof(struct netns_nftables),\n')
        result[name]=s
    name='include/net/net_namespace.h'
    result[name]=replace(texts[name],'\tstruct netns_nftables\tnft;',
        '\t/* Module-private nft state; do not extend the retained host struct net. */')
    name='include/net/netns/generic.h'
    result[name]=replace(texts[name],'\tng = rcu_dereference(net->gen);',
'''#if defined(SC_NFT_NATIVE_REFERENCE) && defined(SC_NFT_STOCK_54_REFERENCE)
#error "Select exactly one namespace ABI profile"
#elif defined(SC_NFT_NATIVE_REFERENCE)
	ng = rcu_dereference(net->gen);
#elif defined(SC_NFT_STOCK_54_REFERENCE)
	/* Exact retained Image witness, not a whole vendor struct definition. */
	ng = rcu_dereference(*(struct net_generic __rcu * const *)
			     ((const char *)net + 3072));
#else
#error "Namespace ABI profile must be selected explicitly"
#endif''')
    return result


def prepare(root,lock):
    if lock.get('version')!=1 or set(lock['files'])!=PATHS:
        raise ValueError('unsupported native namespace source lock')
    before={}
    for name,pin in lock['files'].items():
        p=root/name
        if any(q.is_symlink() for q in [p,*p.parents]) or not p.is_file():
            raise ValueError('namespace source must be an ordinary bounded input')
        raw=p.read_bytes()
        if sha(raw)!=pin['before']:raise ValueError('native namespace source differs: '+name)
        before[name]=raw.decode()
    after=transform(before)
    for name,s in after.items():
        if sha(s.encode())!=lock['files'][name]['after']:
            raise ValueError('native namespace postimage differs: '+name)
    # Validate every input and prospective postimage before changing any file.
    for name,s in after.items():(root/name).write_text(s)
    return {'version':1,'upstream-source-archive-sha256':lock['upstream-source-archive-sha256'],
        'retained-kernel-image-sha256':lock['retained-kernel-image-sha256'],
        'source-changes':lock['files'],'migrated-direct-state-accesses':sum(COUNTS.values()),
        'stock-reference-net-gen-offset':3072,'complete-vendor-struct-net-qualified':False,
        'private-state-size-compiler-check-required':True,'new-module-admission':False,
        'full-fw4-qualified':False,'kernel-replacement':False,'hardware-accessed':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    if a.out.exists():raise ValueError('preserve existing namespace source evidence')
    result=prepare(a.source,json.loads((BASE/'namespace-source.lock.json').read_text()))
    a.out.write_text(json.dumps(result,indent=2)+'\n')
