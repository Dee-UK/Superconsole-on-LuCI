#!/usr/bin/env python3
"""Resealing a future combination cannot hide changes outside declared layers."""
import copy
from pathlib import Path
import runpy
import unittest

BASE=Path(__file__).resolve().parents[1]
API=runpy.run_path(str(BASE/'tools/verify-integrated-source.py'))
identity=API['SOURCE']['identity']
row=lambda h:{'type':'file','mode':420,'sha256':h*64}

class SealedComposition(unittest.TestCase):
    def setUp(self):
        base={'original.c':row('a'),'mmc.c':row('b'),'wireless-parent':row('c'),'eeprom.c':row('d')}
        ppe=copy.deepcopy(base);ppe['eeprom.c']=row('e')
        self.entries=copy.deepcopy(ppe);self.entries.update({'mmc.c':row('f'),'wireless-parent':row('1'),'rtl/driver.c':row('2')})
        self.lock={'source-entries':len(self.entries),'source-inventory-sha256':identity(self.entries),
            'ppe':{'source-entries':len(base),'source-inventory-sha256':identity(base),'compiler-inventory-sha256':identity(ppe)},
            'rtl':{'prefix':'rtl','selected-driver-inventory-sha256':identity({'driver.c':row('2')}),'parents':{'wireless-parent':{'before':'c'*64,'after':'1'*64}}},
            'mmc':{'mmc.c':{'before':'b'*64,'after':'f'*64}},'native-eeprom':{'eeprom.c':{'before':'d'*64,'after':'e'*64}}}
    def check(self):return API['verify'](self.entries,self.lock)
    def reseal(self):self.lock.update({'source-inventory-sha256':identity(self.entries),'source-entries':len(self.entries)})
    def test_complete_forward_seal_and_exact_reverse_chain(self):
        self.assertTrue(self.check()['all-composition-layers-reversed-exactly'])
    def test_unknown_changes_refused_even_if_final_seal_is_rewritten(self):
        for mutate in ['extra','original','driver','parent','mmc','eeprom']:
            old=copy.deepcopy(self.entries);lock=copy.deepcopy(self.lock)
            key={'extra':'unexpected.c','original':'original.c','driver':'rtl/driver.c','parent':'wireless-parent','mmc':'mmc.c','eeprom':'eeprom.c'}[mutate]
            self.entries[key]=row('3');self.reseal()
            with self.subTest(mutate=mutate),self.assertRaises(ValueError):self.check()
            self.entries=old;self.lock=lock

if __name__=='__main__':unittest.main()
