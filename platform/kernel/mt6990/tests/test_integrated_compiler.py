#!/usr/bin/env python3
"""Native compiler selection and firmware/board admission have separate gates."""
import copy
from pathlib import Path
import runpy
import unittest

CHECK=runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/check-integrated-compiler.py'))['check']


def fixture():
    release='6.18.44-sc-mt6990.5'
    modules=[{'name':n,'path':n+'.ko','sha256':('a' if n=='8189es' else 'b')*64,
              'versioned_imports':1,'vermagic':release+' SMP mod_unload modversions aarch64',
              'depends':['cfg80211'] if n=='8189es' else []} for n in ['8189es','cfg80211']]
    report={'kernel_release':release,'modules':modules,'module_count':2,'versioned_imports_matching':2}
    wireless={'selection':'selected','configuration-requirements-met':False,
              'firmware-inventory-complete':False,'limitations':['actual board and per-unit input remain unqualified'],
              'components':[{'symbol':s,'state':v} for s,v in [('CONFIG_RTL8189ES','modular'),('CONFIG_CFG80211','modular'),('CONFIG_MMC','built-in'),('CONFIG_FW_LOADER','built-in')]],
              'required-modules':[{k:r[k] for k in ['name','path','sha256']} for r in modules]}
    return report,{'kernel-release':release,'features':{'wireless-rtl8189es':wireless,
        'native-ppe':{'selection':'selected','configuration-requirements-met':True},
        'power-domain-retention':{'state':'not-selected'}}}


class CompilerGate(unittest.TestCase):
    def test_unresolved_board_does_not_reject_successful_compilation_or_gain_admission(self):
        report,features=fixture();before=copy.deepcopy(features);proof=CHECK(report,features)
        self.assertEqual(features,before)
        self.assertTrue(proof['wireless-compiler-components-qualified'])
        self.assertFalse(proof['declared-wireless-configuration-requirements-met'])
        self.assertFalse(proof['declared-wireless-firmware-inventory-complete'])
        self.assertEqual(proof['declared-wireless-limitations'],before['features']['wireless-rtl8189es']['limitations'])
        for key in ['board-binding-qualified','firmware-admitted','hardware-qualified']:self.assertIs(proof[key],False)

    def test_missing_component_or_module_and_wrong_digest_crc_dependency_refused(self):
        for change in ['component','missing','digest','CRC','dependency','release','duplicate']:
            report,features=fixture()
            if change=='component':features['features']['wireless-rtl8189es']['components'][0]['state']='not-selected'
            elif change=='missing':report['modules'].pop()
            elif change=='digest':report['modules'][0]['sha256']='c'*64
            elif change=='CRC':report['modules'][0]['versioned_imports']=0
            elif change=='dependency':report['modules'][0]['depends']=[]
            elif change=='release':report['modules'][0]['vermagic']='other'
            else:report['modules'].append(copy.deepcopy(report['modules'][0]))
            with self.subTest(change=change),self.assertRaises(ValueError):CHECK(report,features)

    def test_ppe_and_unproven_domain_safeguards_retained(self):
        for name,key,value in [('native-ppe','configuration-requirements-met',False),
                              ('native-ppe','selection','not-selected'),
                              ('power-domain-retention','state','built-in')]:
            report,features=fixture();features['features'][name][key]=value
            with self.subTest(name=name,key=key),self.assertRaises(ValueError):CHECK(report,features)


class Integrated2Release(unittest.TestCase):
    def test_release_is_a_parameter_and_defaults_to_integrated_1(self):
        report,features=fixture()
        with self.assertRaises(ValueError):CHECK(report,features,'6.18.44-sc-mt6990.6')
        for r in report['modules']:r['vermagic']=r['vermagic'].replace('mt6990.5','mt6990.6')
        report['kernel_release']=features['kernel-release']='6.18.44-sc-mt6990.6'
        self.assertEqual(CHECK(report,features,'6.18.44-sc-mt6990.6')['module-count'],2)


if __name__=='__main__':unittest.main()
