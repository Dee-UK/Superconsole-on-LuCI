#!/usr/bin/env python3
"""Private namespace preparation must fail before mutation on drift or conflict."""
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest

API=runpy.run_path(str(Path(__file__).resolve().parents[1]/'nft/prepare-namespace.py'))
sha=lambda raw:hashlib.sha256(raw).hexdigest()


def fixture():
    texts={n:'net->nft.field;\n'*count for n,count in API['COUNTS'].items()}
    n='net/netfilter/nf_tables_api.c'
    texts[n]='#include <net/net_namespace.h>\nstatic LIST_HEAD(nf_tables_expressions);\nstatic struct pernet_operations nf_tables_net_ops = {\n};\n'+texts[n]
    texts['include/net/netfilter/nf_tables.h']='struct module;\n'+texts['include/net/netfilter/nf_tables.h']
    texts['include/net/net_namespace.h']='\tstruct netns_nftables\tnft;\n'
    texts['include/net/netns/generic.h']='\tng = rcu_dereference(net->gen);\n'
    return texts


class Namespace(unittest.TestCase):
    def test_private_allocation_and_explicit_abi_profiles(self):
        before=fixture();after=API['transform'](before)
        self.assertEqual(set(after),API['PATHS'])
        self.assertFalse(any('->nft.' in text for text in after.values()))
        core=after['net/netfilter/nf_tables_api.c']
        self.assertIn('.id\t\t= &sc_nft_net_id',core)
        self.assertIn('.size\t\t= sizeof(struct netns_nftables)',core)
        self.assertIn('EXPORT_SYMBOL_GPL(sc_nft_pernet)',core)
        self.assertNotIn('struct netns_nftables\tnft;',after['include/net/net_namespace.h'])
        header=after['include/net/netns/generic.h']
        self.assertIn('SC_NFT_STOCK_54_REFERENCE',header)
        self.assertIn('((const char *)net + 3072)',header)
        self.assertIn('Select exactly one namespace ABI profile',header)
        self.assertIn('Namespace ABI profile must be selected explicitly',header)
        self.assertEqual(sum(API['COUNTS'].values()),113)
        self.assertIn('->nft.',before['net/netfilter/nf_tables_api.c'])

    def test_missing_count_anchor_and_existing_consumer_refused(self):
        for mode in ['missing','count','anchor','conflict']:
            texts=fixture()
            if mode=='missing':texts.pop('include/net/netns/generic.h')
            elif mode=='count':texts['net/netfilter/nft_dynset.c']+='net->nft.extra;'
            elif mode=='anchor':texts['include/net/netfilter/nf_tables.h']+='struct module;\n'
            else:texts['include/net/netns/generic.h']+='sc_nft_pernet'
            with self.subTest(mode=mode),self.assertRaises(ValueError):API['transform'](texts)

    def test_preimage_postimage_and_repeat_refused_without_partial_mutation(self):
        texts=fixture();after=API['transform'](texts)
        lock={'version':1,'files':{n:{'before':sha(s.encode()),'after':sha(after[n].encode())} for n,s in texts.items()},
              'upstream-source-archive-sha256':'a'*64,'retained-kernel-image-sha256':'b'*64}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            for n,s in texts.items():(root/n).parent.mkdir(parents=True,exist_ok=True);(root/n).write_text(s)
            name='include/net/netns/generic.h'
            for field in ['before','after']:
                original=lock['files'][name][field];lock['files'][name][field]='c'*64
                with self.assertRaises(ValueError):API['prepare'](root,lock)
                self.assertEqual({n:(root/n).read_text() for n in texts},texts)
                lock['files'][name][field]=original
            result=API['prepare'](root,lock)
            self.assertEqual(result['migrated-direct-state-accesses'],113)
            self.assertFalse(result['new-module-admission'])
            with self.assertRaises(ValueError):API['prepare'](root,lock)


if __name__=='__main__':unittest.main()
