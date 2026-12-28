#!/usr/bin/env python3
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('contract', BASE / 'tools/verify-artifacts.py')
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
MANIFEST = json.loads((BASE.parent / 'mt6890/cohorts/e5-integration-1.json').read_text())

class ContractTests(unittest.TestCase):
    def test_observed_cohort(self):
        c.validate(MANIFEST)
        with self.assertRaises(ValueError): c.validate(MANIFEST, firmware=True)

    def test_per_unit_wireless_calibration_requires_software_integration(self):
        import runpy
        contract = json.loads((BASE/'features/profiles/e5-250ma.json').read_text())['board-contracts']['wireless-calibration']
        requirements = runpy.run_path(str(BASE/'wireless/calibration.py'))['CONFIG']
        contract.update({'required-config': requirements, 'observed-config': requirements,
                         'configuration-requirements-met': True})
        m = self.alpha_fixture()
        for name in ('wireless-calibration-source.json', 'wireless-calibration-dt.json'):
            m['artifacts'][name] = 'a'*64
        m['features'].setdefault('board-contracts', {})['wireless-calibration'] = contract
        with self.assertRaisesRegex(ValueError, 'calibration integration unresolved'):
            c.validate(m, True, 'platform-alpha')
        contract['software-integration-complete'] = True
        c.validate(m, True, 'platform-alpha')
        contract['observed-config'] = dict(requirements, CONFIG_FW_LOADER_USER_HELPER='n')
        contract['configuration-requirements-met'] = False
        with self.assertRaisesRegex(ValueError, 'calibration integration unresolved'):
            c.validate(m, True, 'platform-alpha')

    def test_v2_features(self):
        m = json.loads((BASE.parent / 'mt6890/cohorts/e5-integration-1-features-1.json').read_text())
        c.validate(m)
        for key in ('config-sha256','module-cohort-sha256'):
            broken=copy.deepcopy(m);broken['features'][key]='a'*64
            with self.assertRaises(ValueError): c.validate(broken)
        broken=copy.deepcopy(m);broken['features']['features']['wireless-stack']['state']='assumed'
        with self.assertRaises(ValueError): c.validate(broken)
        broken=copy.deepcopy(m);del broken['features']['features']['wireless-stack']['firmware']
        with self.assertRaises(ValueError): c.validate(broken)

    def test_dsa_firmware_cannot_use_old_cohort_to_omit_runtime_admission(self):
        m = self.alpha_fixture()
        m['features']['features']['ethernet-switch'] = {'selection': 'selected', 'implementation': 'dsa-mt7530'}
        with self.assertRaisesRegex(ValueError, 'DSA firmware input requires cohort v3'):
            c.validate(m, True, 'platform-alpha')

    def test_firmware_rejects_unselected_compiled_feature(self):
        m = json.loads((BASE.parent / 'mt6890/cohorts/e5-integration-1-features-1.json').read_text())
        m['integration-scope']='firmware-assembly'
        for row in m['features']['features'].values():
            row['configuration-requirements-met']=True;row['firmware-inventory-complete']=True
            if row['selection']=='pending':row['selection']='not-selected'
        m['features']['features']['emmc']['selection']='not-selected'
        m['features']['features']['emmc']['configuration-requirements-met']=False
        with self.assertRaisesRegex(ValueError,'feature requirements unresolved'):c.validate(m)

    def alpha_fixture(self):
        m=json.loads((BASE.parent/'mt6890/cohorts/e5-integration-1-features-1.json').read_text())
        m['integration-scope']='firmware-assembly';m['artifacts']['fixture.dtb']='a'*64;m['device-tree']['artifacts']=['fixture.dtb']
        for name in ('boot','storage','runtime-dependencies'):m[name]['complete']=True
        m['qualification']['targets']={'platform-alpha':{'scope':'software-assembly','deployment-authorised':False}}
        m['features']['features']={'display':{'selection':'pending','state':'not-selected','components':[],'required-modules':[],'firmware':[],
            'firmware-inventory-complete':False,'configuration-requirements-met':False,'alpha-required':False}}
        return m

    def test_alpha_optional_only(self):
        m=self.alpha_fixture();c.validate(m,True,'platform-alpha')
        with self.assertRaisesRegex(ValueError,'feature requirements unresolved'):c.validate(m,True)
        m['features']['features']['display']['alpha-required']=True
        with self.assertRaisesRegex(ValueError,'feature requirements unresolved'):c.validate(m,True,'platform-alpha')

    def test_alpha_does_not_relax_integrity_or_scope(self):
        m=self.alpha_fixture();m['boot']['complete']=False
        with self.assertRaisesRegex(ValueError,'unresolved boot'):c.validate(m,True,'platform-alpha')
        m=self.alpha_fixture();del m['qualification']['targets']
        with self.assertRaisesRegex(ValueError,'scope not explicitly declared'):c.validate(m,True,'platform-alpha')

    def test_alpha_publication_is_structural_not_default_firmware_admission(self):
        m=self.alpha_fixture();m['qualification']['published-target']='platform-alpha'
        c.validate(m)  # The normal publication hook can inspect this declared scope.
        c.validate(m,True,'platform-alpha')
        for firmware in (False,True):
            with self.assertRaisesRegex(ValueError,'published only for Platform Alpha'):
                c.validate(m,firmware,'release')
        with self.assertRaisesRegex(ValueError,'published only for Platform Alpha'):c.validate(m,True)
        m['boot']['complete']=False
        with self.assertRaisesRegex(ValueError,'unresolved boot'):c.validate(m)

    def test_published_alpha_cannot_promote_module_packaging_or_unknown_scope(self):
        m=self.alpha_fixture();m['qualification']['published-target']='platform-alpha'
        m['integration-scope']='module-packaging'
        c.validate(m)
        with self.assertRaisesRegex(ValueError,'not released for firmware assembly'):c.validate(m,True,'platform-alpha')
        for value in ('unknown',True,None):
            m['qualification']['published-target']=value
            with self.assertRaises(ValueError):c.validate(m)

    def test_physical_identity_required_for_alpha(self):
        m=self.alpha_fixture()
        row=copy.deepcopy(m['features']['features']['display'])
        row.update({'selection':'selected','configuration-requirements-met':True,'firmware-inventory-complete':True,'alpha-required':True})
        m['features']['features']['mac-provisioning']=row
        for target in ('release','platform-alpha'):
            # Remove the unrelated optional pending display for release admission.
            fixture=copy.deepcopy(m);del fixture['features']['features']['display']
            with self.assertRaisesRegex(ValueError,'physical interface identity unresolved'):c.validate(fixture,True,target)
            fixture['features']['board-contracts']={'hardware-identity':{'version':1,'software-provisioning-complete':True}}
            c.validate(fixture,True,target)
            fixture['features']['board-contracts']['hardware-identity']['version']=True
            with self.assertRaisesRegex(ValueError,'physical interface identity unresolved'):c.validate(fixture,True,target)

    def test_invalid_identity(self):
        for key, value in [('contract-version', True), ('contract-version', 2), ('cohort-id', '../escape')]:
            m = copy.deepcopy(MANIFEST); m[key] = value
            with self.assertRaises(ValueError): c.validate(m)

    def test_missing_or_unsafe_artifact(self):
        for name in ['../Image.gz', '/tmp/Image.gz', 'nested/file']:
            m = copy.deepcopy(MANIFEST); m['artifacts'][name] = 'a'*64
            with self.assertRaises(ValueError): c.validate(m)
        m = copy.deepcopy(MANIFEST); del m['artifacts']['modules.tar.gz']
        with self.assertRaises(ValueError): c.validate(m)

    def test_no_promotion_by_label(self):
        m = copy.deepcopy(MANIFEST); m['integration-scope'] = 'firmware-assembly'
        with self.assertRaises(ValueError): c.validate(m)
        m['device-tree']['artifacts'] = ['test.dtimg']; m['artifacts']['test.dtimg'] = 'a'*64
        with self.assertRaises(ValueError): c.validate(m)

    def fixture(self, root):
        m = copy.deepcopy(MANIFEST)
        for name in m['artifacts']: (root/name).write_bytes(b'test')
        (root/'kernel.release').write_text(m['kernel-release']+'\n')
        (root/'module-cohort.json').write_text(json.dumps({'kernel_release':m['kernel-release'], 'symvers_sha256':hashlib.sha256(b'test').hexdigest()}))
        m['artifacts'] = {n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in m['artifacts']}
        return m

    def test_v2_cannot_omit_modular_dependency(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); m=self.fixture(root); m['contract-version']=2
            (root/'kernel.config').write_text('CONFIG_WIFI=m\n')
            modules=[{'name':n,'path':n+'.ko','sha256':h*64,'depends':d} for n,h,d in [('wifi','a',['base']),('base','b',[])]]
            report={'kernel_release':m['kernel-release'],'symvers_sha256':m['artifacts']['Module.symvers'],'modules':modules}
            (root/'module-cohort.json').write_text(json.dumps(report))
            m['artifacts']={n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in m['artifacts']}
            m['features']={'schema':3,'device':m['profile']['device'],'soc':m['profile']['soc'],'kernel-release':m['kernel-release'],
                'config-sha256':m['artifacts']['kernel.config'],'module-cohort-sha256':m['artifacts']['module-cohort.json'],
                'features':{'wifi':{'selection':'selected','state':'modular','components':[{'symbol':'CONFIG_WIFI','state':'modular','module':'wifi'}],
                    'required-modules':[{k:v for k,v in r.items() if k!='depends'} for r in modules],
                    'firmware':['radio.bin'],'firmware-inventory-complete':False,'configuration-requirements-met':True}}}
            c.verify(m,root)
            m['features']['features']['wifi']['exclusive-config-symbols']=['CONFIG_WIFI']
            with self.assertRaisesRegex(ValueError,'competing feature providers'):c.verify(m,root)
            del m['features']['features']['wifi']['exclusive-config-symbols']
            m['features']['features']['wifi']['required-modules'].pop()
            with self.assertRaises(ValueError): c.verify(m,root)

    def test_unversioned_origin_bound_to_payload_and_compilation(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);m=self.fixture(root)
            (root/'kernel.config').write_text('# CONFIG_MODVERSIONS is not set\n')
            (root/'Image.abi-only').write_bytes(b'original compiled image')
            sha=lambda name:hashlib.sha256((root/name).read_bytes()).hexdigest()
            compilation={'id':'original-job','source-commit':'a'*40,'archive-manifest-sha256':'b'*64}
            record={'schema':1,'build-id':'original-job','source-commit':'a'*40,'archive-manifest-sha256':'b'*64,'kernel-config-sha256':sha('kernel.config'),'symvers-sha256':sha('Module.symvers'),'kernel-image-sha256':sha('Image.abi-only'),'modules':{'test.ko':'c'*64}}
            (root/'module-origin.json').write_text(json.dumps(record))
            report={'kernel_release':m['kernel-release'],'symvers_sha256':sha('Module.symvers'),'module-verification-version':2,'verification_mode':'unversioned-exact-build-origin','versioned_imports_matching':0,'module_count':1,'modules':[{'path':'test.ko','sha256':'c'*64,'versioned_imports':0}], 'origin':{'artifact':'module-origin.json','kernel_image_artifact':'Image.abi-only','sha256':sha('module-origin.json'),'kernel_config_sha256':sha('kernel.config'),'kernel_image_sha256':sha('Image.abi-only'),'build_id':'original-job','source_commit':'a'*40,'archive_manifest_sha256':'b'*64}}
            def write_report(r):
                (root/'module-cohort.json').write_text(json.dumps(r))
                m['artifacts']={n:sha(n) for n in [*m['artifacts'],'module-origin.json','Image.abi-only']}
            m['build']['compilation-origin']=compilation;write_report(report);c.verify(m,root)
            for key,value in [('module-verification-version',None),('versioned_imports_matching',1),('verification_mode','assumed')]:
                bad=copy.deepcopy(report);bad[key]=value;write_report(bad)
                with self.assertRaises(ValueError):c.verify(m,root)
            write_report(report);m['build']['compilation-origin']['id']='another-job'
            with self.assertRaisesRegex(ValueError,'compilation origin'):c.verify(m,root)
            m['build']['compilation-origin']=compilation.copy();m['build']['compilation-origin']['id']='original-job'
            bad=copy.deepcopy(report);bad['modules']=[];write_report(bad)
            with self.assertRaisesRegex(ValueError,'inventory differs'):c.verify(m,root)
            write_report(report);bad=copy.deepcopy(report);bad['origin']['kernel_image_sha256']='d'*64;write_report(bad)
            with self.assertRaises(ValueError):c.verify(m,root)

    def test_shared_provider_cannot_hide_a_consumer(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);m=self.fixture(root);m['contract-version']=2
            (root/'kernel.config').write_text('CONFIG_BASE=y\n# CONFIG_FAN is not set\n')
            (root/'module-cohort.json').write_text(json.dumps({'kernel_release':m['kernel-release'],'symvers_sha256':m['artifacts']['Module.symvers'],'modules':[]}))
            m['artifacts']={n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in m['artifacts']}
            row={'selection':'not-selected','state':'not-selected','selection-symbols':['CONFIG_FAN'],'components':[{'symbol':'CONFIG_BASE','state':'built-in'},{'symbol':'CONFIG_FAN','state':'not-selected'}],'required-modules':[],'firmware':[],'firmware-inventory-complete':True,'configuration-requirements-met':True}
            m['features']={'schema':3,'device':m['profile']['device'],'soc':m['profile']['soc'],'kernel-release':m['kernel-release'],'config-sha256':m['artifacts']['kernel.config'],'module-cohort-sha256':m['artifacts']['module-cohort.json'],'features':{'fan':row}}
            c.verify(m,root)
            for invalid in [[],['CONFIG_OTHER'],['CONFIG_FAN']*2]:
                row['selection-symbols']=invalid
                with self.assertRaises(ValueError):c.validate(m)
            row['selection-symbols']=['CONFIG_FAN'];del row['selection-symbols']
            with self.assertRaisesRegex(ValueError,'hides compiled consumer'):c.verify(m,root)
            row['selection-symbols']=['CONFIG_FAN'];row['components'][1]['state']='built-in'
            (root/'kernel.config').write_text('CONFIG_BASE=y\nCONFIG_FAN=y\n');m['artifacts']['kernel.config']=hashlib.sha256((root/'kernel.config').read_bytes()).hexdigest();m['features']['config-sha256']=m['artifacts']['kernel.config']
            with self.assertRaisesRegex(ValueError,'hides compiled consumer'):c.verify(m,root)

    def test_explicit_provider_metadata(self):
        m=json.loads((BASE.parent/'mt6890/cohorts/e5-integration-4.json').read_text())
        m['features']['schema']=3
        row=m['features']['features']['ethernet-switch']
        row.update({'implementation':'swconfig-mt753x','available-implementations':['swconfig-mt753x','dsa-mt7530'],'preferred-implementation':'dsa-mt7530'})
        c.validate(m)
        for provider in (None,'unknown'):
            bad=copy.deepcopy(m);bad['features']['features']['ethernet-switch']['implementation']=provider
            with self.assertRaises(ValueError):c.validate(bad)
        for field in ('implementation', 'preferred-implementation'):
            bad=copy.deepcopy(m);del bad['features']['features']['ethernet-switch'][field]
            with self.assertRaises(ValueError):c.validate(bad)
        bad=copy.deepcopy(m);bad['features']['schema']=2
        with self.assertRaises(ValueError):c.validate(bad)
        bad=copy.deepcopy(m);bad['features']['schema']=True
        with self.assertRaises(ValueError):c.validate(bad)

    def test_payload_corruption_and_symlink(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); m=self.fixture(root); c.verify(m,root)
            (root/'Image.gz').write_bytes(b'corrupt')
            with self.assertRaises(ValueError): c.verify(m,root)
            (root/'Image.gz').unlink(); (root/'Image.gz').symlink_to(root/'System.map')
            with self.assertRaises(ValueError): c.verify(m,root)

    def test_cross_cohort_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); m=self.fixture(root)
            p=root/'module-cohort.json'; p.write_text(json.dumps({'kernel_release':'6.12.112','symvers_sha256':'a'*64}))
            m['artifacts'][p.name]=hashlib.sha256(p.read_bytes()).hexdigest()
            with self.assertRaises(ValueError): c.verify(m,root)

if __name__ == '__main__': unittest.main()
