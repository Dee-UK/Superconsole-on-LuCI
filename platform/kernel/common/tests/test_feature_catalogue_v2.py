#!/usr/bin/env python3
"""New catalogue edition cannot silently change frozen selections or hide a hold."""
import copy
import json
from pathlib import Path
import runpy
import subprocess
import sys
import unittest

BASE=Path(__file__).resolve().parents[1]
API=runpy.run_path(str(BASE/'tools/feature-manifest.py'))

class CatalogueEdition(unittest.TestCase):
    def setUp(self):
        self.old=json.loads((BASE/'features/catalogue.json').read_text())
        self.new=json.loads((BASE/'features/catalogue-v2.json').read_text())
        self.cat={'features':{'power-domain-retention':self.new['features']['power-domain-retention']}}
        self.profile={'device':'board','soc':'mt6890','features':{'power-domain-retention':{'selection':'not-selected'}}}
        self.config={'CONFIG_PM_GENERIC_DOMAINS':'y','CONFIG_MTK_SCPSYS':'y'}
        self.cohort={'kernel_release':'fixture','modules':[]}
    def report(self):return API['resolve'](self.cat,self.profile,self.config,self.cohort)['features']['power-domain-retention']
    def test_frozen_catalogue_is_unchanged_subset_and_same_descriptor_schema(self):
        self.assertEqual(self.old['schema'],3);self.assertEqual(self.new['schema'],3)
        self.assertEqual(set(self.new['features'])-set(self.old['features']),{'power-domain-retention'})
        self.assertEqual(self.old['features'],{k:v for k,v in self.new['features'].items() if k in self.old['features']})
        self.assertEqual(self.cat['features']['power-domain-retention']['implementations']['mt6890'],self.cat['features']['power-domain-retention']['implementations']['mt6990'])
    def test_shared_domains_do_not_select_hold_and_selected_hold_needs_all_prerequisites(self):
        self.assertTrue(self.report()['configuration-requirements-met'])
        self.assertEqual(self.report()['state'],'not-selected')
        self.profile['features']['power-domain-retention']['selection']='selected'
        self.assertFalse(self.report()['configuration-requirements-met'])
        self.config['CONFIG_MTK_GENPD_CONSUMER']='y'
        self.assertTrue(self.report()['configuration-requirements-met'])
        del self.config['CONFIG_MTK_SCPSYS']
        self.assertFalse(self.report()['configuration-requirements-met'])
    def test_active_hold_cannot_be_hidden_or_unspecified(self):
        self.config['CONFIG_MTK_GENPD_CONSUMER']='y'
        self.assertFalse(self.report()['configuration-requirements-met'])
        self.profile['features']={}
        with self.assertRaises(ValueError):self.report()
    def test_cli_explicit_catalogue_and_default_backcompat(self):
        helptext=subprocess.check_output([sys.executable,'-I',str(BASE/'tools/feature-manifest.py'),'--help'],text=True)
        self.assertIn('--catalogue',helptext)
        # Existing frozen generators keep their original default. New profiles
        # explicitly pin edition 2; supplying a frozen profile must fail closed.
        oldprofile=json.loads((BASE/'features/profiles/y5-210mu.json').read_text())
        with self.assertRaisesRegex(ValueError,'explicitly select every'):API['resolve'](self.new,oldprofile,{},self.cohort)
        candidate=json.loads((BASE/'features/profiles/y5-storage-candidate.json').read_text())
        self.assertEqual(set(candidate['features']),set(self.new['features']))
        self.assertEqual(candidate['features']['power-domain-retention']['selection'],'selected')

if __name__=='__main__':unittest.main()
