#!/usr/bin/env python3
"""Radio packaging must include its native bus provider in new catalogue editions."""
import copy
import json
from pathlib import Path
import runpy
import unittest

BASE=Path(__file__).resolve().parents[1]
API=runpy.run_path(str(BASE/'tools/feature-manifest.py'))


class RadioBus(unittest.TestCase):
    def setUp(self):
        self.old=json.loads((BASE/'features/catalogue-v2.json').read_text())
        self.new=json.loads((BASE/'features/catalogue-v3.json').read_text())
        self.cat={'features':{'wireless-mt7915':self.new['features']['wireless-mt7915']}}
        self.profile={'device':'candidate','soc':'mt6890','features':{'wireless-mt7915':{'selection':'selected'}}}
        self.config={s:'m' for s in ['CONFIG_MT76_CORE','CONFIG_MT76_CONNAC_LIB','CONFIG_MT7915E','CONFIG_PCIE_MEDIATEK_COLGIN']}
        self.modules=[{'name':n,'path':n+'.ko','sha256':'a'*64,'depends':deps} for n,deps in
            [('mt76',[]),('mt76_connac_lib',['mt76']),('mt7915e',['mt76_connac_lib']),('pcie_mediatek_colgin',[])]]

    def report(self):return API['resolve'](self.cat,self.profile,self.config,{'kernel_release':'fixture','modules':self.modules})['features']['wireless-mt7915']

    def test_only_explicit_bus_dependency_changes_and_old_editions_remain_separate(self):
        expected=copy.deepcopy(self.old);impl=expected['features']['wireless-mt7915']['implementations']['mt6890']
        impl['components'].append({'symbol':'CONFIG_PCIE_MEDIATEK_COLGIN','module':'pcie_mediatek_colgin'})
        actual=self.new['features']['wireless-mt7915']['implementations']['mt6890']
        self.assertIn('PCIe host provider',actual['runtime-requirements'][-1])
        impl['runtime-requirements'].append(actual['runtime-requirements'][-1])
        self.assertEqual(self.new,expected);self.assertEqual(self.new['schema'],3)
        p=json.loads((BASE/'features/profiles/e5-cellular-candidate.json').read_text())
        self.assertEqual(set(p['features']),set(self.new['features']))
        self.assertEqual(p['features']['power-domain-retention']['selection'],'not-selected')

    def test_selected_radio_requires_compiled_and_packaged_host(self):
        r=self.report();self.assertTrue(r['configuration-requirements-met'])
        self.assertEqual({x['name'] for x in r['required-modules']},{x['name'] for x in self.modules})
        self.config['CONFIG_PCIE_MEDIATEK_COLGIN']='n'
        self.assertFalse(self.report()['configuration-requirements-met'])
        self.config['CONFIG_PCIE_MEDIATEK_COLGIN']='m';self.modules.pop()
        with self.assertRaisesRegex(ValueError,'module absent'):self.report()

    def test_bus_and_shared_libraries_do_not_select_a_radio(self):
        self.profile['features']['wireless-mt7915']['selection']='not-selected'
        self.config['CONFIG_MT7915E']='n'
        r=self.report();self.assertEqual(r['state'],'not-selected');self.assertTrue(r['configuration-requirements-met'])
        self.config['CONFIG_MT7915E']='m';self.assertFalse(self.report()['configuration-requirements-met'])


if __name__=='__main__':unittest.main()
