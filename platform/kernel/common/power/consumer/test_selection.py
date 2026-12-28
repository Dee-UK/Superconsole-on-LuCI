#!/usr/bin/env python3
"""Explicit native holds cannot accidentally activate inherited domain consumers."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import struct
import tempfile
import unittest

BASE=Path(__file__).resolve().parent
def module(name):
    spec=importlib.util.spec_from_file_location(name,BASE/(name+'.py'))
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
API=module('check-selection')
PREP=module('prepare-native')
cell=lambda *v:struct.pack('>'+'I'*len(v),*v)


class Selection(unittest.TestCase):
    def setUp(self):
        self.header=b'#define DOMAIN_MSDC 10\n'
        self.tree={'/':{},'/bus':{'compatible':b'simple-bus\0'},
            '/provider':{'compatible':b'test,pd\0','#power-domain-cells':cell(1),'phandle':cell(42)},
            '/bus/storage':{'compatible':b'test,hold\0','power-domains':cell(42,10)},
            '/bus/other':{'compatible':b'test,hold\0','power-domains':cell(42,11),'status':b'disabled\0'}}
        self.c={'version':1,'driver-compatibles':['test,hold'],'selected-nodes':['/bus/storage'],
            'disabled-nodes':['/bus/other'],'native-parent-buses':{'/bus':'simple-bus'}}
        self.domains={'version':1,'binding-sha256':hashlib.sha256(self.header).hexdigest(),
            'provider':{'node':'/provider','compatible':'test,pd'},
            'links':[{'node':'/bus/storage','compatible':'test,hold','domain-symbol':'DOMAIN_MSDC'}]}
    def check(self):return API.verify(self.tree,self.header,self.c,self.domains)
    def test_only_declared_hold_and_native_parent_are_admitted(self):
        self.assertEqual(self.check()['selected-native-consumers'],['/bus/storage'])
        self.assertFalse(self.check()['system-suspend-qualified'])
    def test_unexpected_enabled_consumer_refused_even_with_uppercase_alias(self):
        for action in ['enabled','extra','uppercase','lost','disabled-parent']:
            tree=copy.deepcopy(self.tree)
            if action=='enabled':self.tree['/bus/other']['status']=b'okay\0'
            if action in ['extra','uppercase']:
                self.tree['/bus/extra']={'compatible':b'TEST,HOLD\0' if action=='uppercase' else b'test,hold\0','power-domains':cell(42,11)}
            if action=='lost':del self.tree['/bus/storage']
            if action=='disabled-parent':self.tree['/bus']['status']=b'disabled\0'
            with self.subTest(action=action),self.assertRaises(ValueError):self.check()
            self.tree=tree
    def test_wrong_domain_missing_bus_and_unproven_link_refused(self):
        self.tree['/bus/storage']['power-domains']=cell(42,11)
        with self.assertRaises(ValueError):self.check()
        self.tree['/bus/storage']['power-domains']=cell(42,10)
        self.tree['/bus']['compatible']=b'test,nonbus\0'
        with self.assertRaises(ValueError):self.check()
        self.tree['/bus']['compatible']=b'simple-bus\0';self.domains['links'][0]['node']='/bus/other'
        with self.assertRaises(ValueError):self.check()


class SourcePreparation(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve();self.owned=self.root/'owned';self.owned.mkdir()
        self.oldbase=PREP.BASE;PREP.BASE=self.owned;self.addCleanup(setattr,PREP,'BASE',self.oldbase)
        lock=json.loads((BASE/'native-source.lock.json').read_text())
        for name in lock['owned-source']:shutil.copyfile(BASE/name,self.owned/name)
        self.tree=self.root/'linux';self.tree.mkdir()
        for soc in ['mt6890','mt6990']:
            lock['families'][soc]={}
            for n,raw in [('drivers/pmdomain/mediatek/Makefile',b'# native source\n'),
                          ('drivers/pmdomain/mediatek/Kconfig',b'menu "Native PM"\n\nendmenu\n')]:
                f=self.tree/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(raw)
                lock['families'][soc][n]=hashlib.sha256(raw).hexdigest()
        (self.owned/'native-source.lock.json').write_text(json.dumps(lock))
    def test_one_owned_source_and_default_off_config_for_each_family(self):
        for soc in ['mt6890','mt6990']:
            target=self.root/soc;shutil.copytree(self.tree,target)
            PREP.prepare(target,soc,self.root/(soc+'.json'))
            self.assertEqual((target/PREP.SOURCE).read_bytes(),b''.join((BASE/n).read_bytes() for n in ['native-prefix.inc','lifecycle.inc','native-suffix.inc']))
            self.assertIn('CONFIG_MTK_GENPD_CONSUMER',(target/'drivers/pmdomain/mediatek/Makefile').read_text())
            self.assertFalse(json.loads((self.root/(soc+'.json')).read_text())['default-selected'])
    def test_all_preimages_checked_before_any_source_write(self):
        f=self.tree/'drivers/pmdomain/mediatek/Kconfig';f.write_text('changed\n')
        old=(self.tree/'drivers/pmdomain/mediatek/Makefile').read_bytes()
        with self.assertRaises(ValueError):PREP.prepare(self.tree,'mt6890',self.root/'out.json')
        self.assertFalse((self.tree/PREP.SOURCE).exists());self.assertFalse((self.root/'out.json').exists())
        self.assertEqual((self.tree/'drivers/pmdomain/mediatek/Makefile').read_bytes(),old)


if __name__=='__main__':unittest.main()
