#!/usr/bin/env python3
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import unittest
p=Path(__file__).resolve().parents[1]/'tools/feature-manifest.py'
s=importlib.util.spec_from_file_location('features',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class Features(unittest.TestCase):
 def setUp(self):
  self.cat={'features':{'wifi':{'implementations':{'soc':{'components':[{'symbol':'CONFIG_WIFI','module':'wifi'}],'firmware':['radio.bin'],'firmware-inventory-complete':False}}}}}
  self.profile={'device':'board','soc':'soc','features':{'wifi':{'selection':'selected'}}}
  self.cohort={'kernel_release':'1','modules':[{'name':'wifi','depends':['base'],'path':'wifi.ko','sha256':'a'*64},{'name':'base','depends':[],'path':'base.ko','sha256':'b'*64}]}
 def run_report(self,config):return m.resolve(self.cat,self.profile,config,self.cohort)['features']['wifi']
 def test_modular_closure(self):
  r=self.run_report({'CONFIG_WIFI':'m'});self.assertEqual(r['state'],'modular');self.assertEqual(len(r['required-modules']),2);self.assertEqual(r['firmware'],['radio.bin']);self.assertFalse(r['firmware-inventory-complete'])
 def test_builtin(self):
  r=self.run_report({'CONFIG_WIFI':'y'});self.assertEqual(r['state'],'built-in');self.assertEqual(r['required-modules'],[])
 def test_selection_gap(self):
  r=self.run_report({});self.assertEqual(r['state'],'not-selected');self.assertFalse(r['configuration-requirements-met'])
 def test_missing_module_fails(self):
  self.cohort['modules']=[]
  with self.assertRaises(ValueError):self.run_report({'CONFIG_WIFI':'m'})
 def test_dependency_missing(self):
  self.cohort['modules'].pop()
  with self.assertRaises(ValueError):self.run_report({'CONFIG_WIFI':'m'})
 def test_explicit_selection_required(self):
  self.profile['features']={}
  with self.assertRaises(ValueError):self.run_report({})
 def test_unsupported_not_absent(self):
  self.profile['features']['wifi']['selection']='unsupported'
  self.assertEqual(self.run_report({})['state'],'unsupported')
  with self.assertRaises(ValueError):self.run_report({'CONFIG_WIFI':'y'})
 def test_competing_providers(self):
  self.cat['features']['wifi']['implementations']['soc']['exclusive-config-symbols']=['CONFIG_OTHER']
  for value in ('y','m'):
   with self.assertRaises(ValueError):self.run_report({'CONFIG_WIFI':'m','CONFIG_OTHER':value})
  self.run_report({'CONFIG_WIFI':'m'})
 def test_soc_mapping_required(self):
  self.profile['soc']='other'
  with self.assertRaises(ValueError):self.run_report({})
class SharedPrerequisites(unittest.TestCase):
 def setUp(self):
  base=p.parents[1]/'features';self.cat=json.loads((base/'catalogue.json').read_text());self.cat['features']={'fan-pwm':self.cat['features']['fan-pwm']}
  self.profile={'device':'board','soc':'mt6890','features':{'fan-pwm':{'selection':'not-selected'}}}
  self.cohort={'kernel_release':'fixture','modules':[{'name':'pwm_fan','path':'pwm-fan.ko','sha256':'a'*64,'depends':[]}]}
  self.config={'CONFIG_PWM':'y','CONFIG_PWM_MEDIATEK':'y'}
 def report(self):return m.resolve(self.cat,self.profile,self.config,self.cohort)['features']['fan-pwm']
 def test_shared_pwm_does_not_select_a_fan(self):
  r=self.report();self.assertTrue(r['configuration-requirements-met']);self.assertEqual(r['state'],'not-selected');self.assertEqual(r['components'][0]['state'],'built-in')
  self.profile['features']['fan-pwm']['selection']='selected';self.assertFalse(self.report()['configuration-requirements-met'])
 def test_compiled_fan_cannot_be_hidden(self):
  self.config['CONFIG_SENSORS_PWM_FAN']='m';self.assertFalse(self.report()['configuration-requirements-met'])
  self.config['CONFIG_HWMON']='y'
  self.profile['features']['fan-pwm']['selection']='selected';self.assertTrue(self.report()['configuration-requirements-met'])
  self.profile['features']['fan-pwm']['selection']='unsupported'
  with self.assertRaises(ValueError):self.report()
 def test_selected_fan_requires_hwmon_provider(self):
  self.config['CONFIG_SENSORS_PWM_FAN']='m';self.profile['features']['fan-pwm']['selection']='selected'
  self.assertFalse(self.report()['configuration-requirements-met'])
  self.config['CONFIG_HWMON']='y';self.assertTrue(self.report()['configuration-requirements-met'])
 def test_invalid_selection_symbols_rejected(self):
  for symbols in [[],['CONFIG_OTHER'],['CONFIG_SENSORS_PWM_FAN']*2]:
   self.cat['features']['fan-pwm']['implementations']['mt6890']['selection-symbols']=symbols
   with self.assertRaises(ValueError):self.report()

class BootSuccess(unittest.TestCase):
 def test_selected_transport_requires_complete_native_provider(self):
  base=p.parents[1]/'features'
  spec=json.loads((base/'catalogue-v4.json').read_text())['features']['boot-success']
  cat={'features':{'boot-success':spec}}
  profile={'device':'fixture','soc':'mt6890','features':{'boot-success':{'selection':'selected'}}}
  cohort={'kernel_release':'fixture','modules':[]}
  config={c['symbol']:'y' for c in spec['implementations']['mt6890']['components']}
  def report(values):return m.resolve(cat,profile,values,cohort)['features']['boot-success']
  row=report(config);self.assertTrue(row['configuration-requirements-met'])
  self.assertEqual(row['state'],'built-in');self.assertEqual(row['required-modules'],[]);self.assertEqual(row['firmware'],[])
  for symbol in config:
   missing=dict(config);missing[symbol]='n';self.assertFalse(report(missing)['configuration-requirements-met'])
  profile['soc']='mt6990'
  self.assertFalse(report({'CONFIG_NVMEM':'y','CONFIG_SC_LK_AB0_BOOT_CONTROL':'y'})['configuration-requirements-met'])
  profile['features']['boot-success']['selection']='not-selected'
  self.assertTrue(report({'CONFIG_NVMEM':'y'})['configuration-requirements-met'])

class ProfileOverlay(unittest.TestCase):
 def test_preserve_unit_contracts_and_identity(self):
  base={'device':'board','soc':'soc','features':{'switch':{'selection':'selected','implementation':'legacy'}},'board-contracts':{'hardware-identity':{'software-provisioning-complete':False},'ethernet-switching':{'selected-implementation':'legacy'}}}
  result=m.overlay_profile(base,{'schema':1,'features':{'switch':{'implementation':'dsa'}},'board-contracts':{'ethernet-switching':{'selected-implementation':'dsa'}}})
  self.assertEqual(base['features']['switch']['implementation'],'legacy')
  self.assertEqual(result['features']['switch']['implementation'],'dsa')
  self.assertEqual(result['board-contracts']['hardware-identity'],base['board-contracts']['hardware-identity'])
  for overlay in [{'schema':1,'device':'other'},{'schema':1,'features':{'unknown':{}}},{'schema':1,'board-contracts':{'hardware-identity':{'software-provisioning-complete':True}}}]:
   with self.assertRaises(ValueError):m.overlay_profile(base,overlay)

class SharedWirelessDrivers(unittest.TestCase):
 def setUp(self):
  cat=json.loads((p.parents[1]/'features/catalogue.json').read_text())
  self.cat={'features':{name:cat['features'][name] for name in ['wireless-mt7915','wireless-mt7996']}}
  self.profile={'device':'software-candidate','soc':'mt6990','features':{'wireless-mt7915':{'selection':'not-selected'},'wireless-mt7996':{'selection':'selected'}}}
  self.cohort={'kernel_release':'fixture','modules':[{'name':name,'path':name+'.ko','sha256':'a'*64,'depends':depends} for name,depends in [('mt76',[]),('mt76_connac_lib',['mt76']),('mt7996e',['mt76','mt76_connac_lib'])]]}
  self.config={'CONFIG_MT76_CORE':'m','CONFIG_MT76_CONNAC_LIB':'m','CONFIG_MT7996E':'m'}
 def report(self):return m.resolve(self.cat,self.profile,self.config,self.cohort)['features']
 def test_shared_libraries_do_not_select_another_driver(self):
  rows=self.report();self.assertEqual(rows['wireless-mt7915']['state'],'not-selected');self.assertTrue(rows['wireless-mt7915']['configuration-requirements-met'])
  row=rows['wireless-mt7996'];self.assertEqual(row['state'],'modular');self.assertTrue(row['configuration-requirements-met']);self.assertEqual({r['name'] for r in row['required-modules']},{'mt76','mt76_connac_lib','mt7996e'})
 def test_missing_shared_provider_prevents_complete_selection(self):
  self.config['CONFIG_MT76_CORE']='n';self.assertFalse(self.report()['wireless-mt7996']['configuration-requirements-met'])
 def test_compiled_driver_cannot_be_hidden(self):
  self.profile['features']['wireless-mt7996']['selection']='not-selected';self.assertFalse(self.report()['wireless-mt7996']['configuration-requirements-met'])
 def test_firmware_and_unit_calibration_remain_unqualified(self):
  row=self.report()['wireless-mt7996'];self.assertFalse(row['firmware-inventory-complete']);self.assertIn('mediatek/mt7996/mt7990_wm.bin',row['firmware']);self.assertTrue(all('eeprom' not in name for name in row['firmware']))
  self.profile['soc']='mt6890';self.assertFalse(self.report()['wireless-mt7996']['firmware-inventory-complete'])

class SDIOWirelessSelection(unittest.TestCase):
 def test_shared_cfg80211_does_not_select_sdio_consumer(self):
  cat=json.loads((p.parents[1]/'features/catalogue.json').read_text());cat['features']={'wireless-rtl8189es':cat['features']['wireless-rtl8189es']}
  profile={'device':'candidate','soc':'mt6990','features':{'wireless-rtl8189es':{'selection':'not-selected'}}}
  modules=[{'name':name,'path':name+'.ko','sha256':'a'*64,'depends':deps} for name,deps in [('cfg80211',[]),('8189es',['cfg80211'])]]
  config={'CONFIG_CFG80211':'m','CONFIG_MMC':'y','CONFIG_FW_LOADER':'y'}
  def report():return m.resolve(cat,profile,config,{'kernel_release':'fixture','modules':modules})['features']['wireless-rtl8189es']
  row=report();self.assertEqual(row['state'],'not-selected');self.assertTrue(row['configuration-requirements-met'])
  config['CONFIG_RTL8189ES']='m';self.assertFalse(report()['configuration-requirements-met'])
  profile['features']['wireless-rtl8189es']['selection']='selected';row=report()
  self.assertEqual({r['name'] for r in row['required-modules']},{'cfg80211','8189es'})
  self.assertFalse(row['firmware-inventory-complete']);self.assertFalse(row['configuration-requirements-met'])
  self.assertIn('realtek,calibration-firmware',' '.join(row['runtime-requirements']))

class ModularPPEPrerequisites(unittest.TestCase):
 def test_modular_netfilter_prerequisites_do_not_select_native_ppe(self):
  full=json.loads((p.parents[1]/'features/catalogue.json').read_text());cat={'features':{'native-ppe':full['features']['native-ppe']}}
  names=['nf_conntrack','nf_nat','nf_tables','nf_flow_table','nft_flow_offload'];modules=[{'name':n,'depends':[],'path':n+'.ko','sha256':'a'*64} for n in names]
  symbols=['CONFIG_NF_CONNTRACK','CONFIG_NF_NAT','CONFIG_NF_TABLES','CONFIG_NF_FLOW_TABLE','CONFIG_NFT_FLOW_OFFLOAD'];config={k:'m' for k in symbols}
  for soc in ['mt6890','mt6990']:
   profile={'device':'candidate','soc':soc,'features':{'native-ppe':{'selection':'not-selected'}}}
   row=m.resolve(cat,profile,config,{'kernel_release':'fixture','modules':modules})['features']['native-ppe']
   self.assertEqual(row['state'],'not-selected');self.assertTrue(row['configuration-requirements-met']);self.assertEqual({r['name'] for r in row['required-modules']},set(names))
   with self.assertRaisesRegex(ValueError,'selected feature module absent'):
    m.resolve(cat,profile,config,{'kernel_release':'fixture','modules':modules[:-1]})

class Alternatives(unittest.TestCase):
 def setUp(self):
  self.cat={'features':{'switch':{'preferred-implementation':'dsa','implementations':{'soc':{'alternatives':{
   'legacy':{'components':[{'symbol':'CONFIG_LEGACY','module':'legacy'}],'firmware':[],'firmware-inventory-complete':True,'exclusive-config-symbols':['CONFIG_DSA'],'userspace-interfaces':['legacy switch API']},
   'dsa':{'components':[{'symbol':'CONFIG_DSA','module':'dsa'}],'firmware':[],'firmware-inventory-complete':True,'exclusive-config-symbols':['CONFIG_LEGACY'],'userspace-interfaces':['native DSA/bridge VLAN API']}}}}}}}
  self.profile={'device':'board','soc':'soc','features':{'switch':{'selection':'selected','implementation':'legacy'}}}
  self.cohort={'kernel_release':'1','modules':[{'name':n,'depends':[],'path':n+'.ko','sha256':'a'*64} for n in ['legacy','dsa']]}
 def report(self,config):return m.resolve(self.cat,self.profile,config,self.cohort)['features']['switch']
 def test_selected_legacy_does_not_become_universal(self):
  r=self.report({'CONFIG_LEGACY':'y'});self.assertEqual(r['implementation'],'legacy');self.assertEqual(r['preferred-implementation'],'dsa');self.assertEqual(r['state'],'built-in')
  self.profile['features']['switch']['implementation']='dsa';r=self.report({'CONFIG_DSA':'m'})
  self.assertEqual(r['required-modules'][0]['name'],'dsa');self.assertNotIn('legacy',' '.join(r['userspace-interfaces']))
 def test_missing_and_unknown_selection_rejected(self):
  for selected in (None,'unknown'):
   self.profile['features']['switch']['implementation']=selected
   with self.assertRaisesRegex(ValueError,'explicit supported implementation'):self.report({'CONFIG_LEGACY':'y'})
 def test_competing_controller_rejected_for_both_module_modes(self):
  for selected in ('legacy','dsa'):
   self.profile['features']['switch']['implementation']=selected
   for left in ('y','m'):
    for right in ('y','m'):
     with self.assertRaisesRegex(ValueError,'competing feature providers'):self.report({'CONFIG_LEGACY':left,'CONFIG_DSA':right})
 def test_unselected_checks_all_implementations(self):
  self.profile['features']['switch']={'selection':'not-selected'}
  self.assertTrue(self.report({})['configuration-requirements-met'])
  self.assertFalse(self.report({'CONFIG_LEGACY':'y'})['configuration-requirements-met'])
  self.assertFalse(self.report({'CONFIG_DSA':'m'})['configuration-requirements-met'])
 def test_real_dsa_catalogue_requires_mdio_bus_driver(self):
  cat=json.loads((p.parents[1]/'features/catalogue.json').read_text())
  cat['features']={'ethernet-switch':cat['features']['ethernet-switch']}
  profile={'device':'board','soc':'mt6990','features':{'ethernet-switch':{'selection':'selected','implementation':'dsa-mt7530'}}}
  config={s:'y' for s in ('CONFIG_NET_DSA','CONFIG_NET_DSA_MT7530','CONFIG_NET_DSA_TAG_MTK')}
  def report():return m.resolve(cat,profile,config,{'kernel_release':'1','modules':[]})['features']['ethernet-switch']
  self.assertFalse(report()['configuration-requirements-met'])
  config['CONFIG_NET_DSA_MT7530_MDIO']='y'
  self.assertTrue(report()['configuration-requirements-met'])
  profile['features']['ethernet-switch']={'selection':'not-selected'}
  self.assertFalse(report()['configuration-requirements-met'])
 def test_compiled_candidate_is_not_qualified(self):
  self.profile['features']['switch']['implementation']='dsa';self.cat['features']['switch']['implementations']['soc']['alternatives']['dsa']['unresolved']='board migration pending'
  r=self.report({'CONFIG_DSA':'y'});self.assertFalse(r['configuration-requirements-met']);self.assertIn('board migration pending',r['limitations'])

class FrontPanelContract(unittest.TestCase):
 def test_mutable_device_profiles_explicitly_select_expanded_catalogue(self):
  base=p.parents[1]/'features';cat=json.loads((base/'catalogue.json').read_text())
  snapshots={}
  for path in (p.parents[2]).glob('*/cohorts/*.json'):
   record=json.loads(path.read_text());assembly=record.get('assembly',{})
   if assembly.get('frozen') is True:
    snapshots[record['artifacts'][assembly['profile-artifact']]]=record
  for profile_path in sorted((base/'profiles').glob('*.json')):
   if profile_path.name.endswith('.overlay.json'):continue
   profile=json.loads(profile_path.read_text())
   snapshot=snapshots.get(hashlib.sha256(profile_path.read_bytes()).hexdigest())
   if snapshot is not None:
    self.assertEqual(set(profile['features']),set(snapshot['features']['features']))
    self.assertEqual(profile['board-contracts']['alpha-freeze']['cohort-id'],snapshot['cohort-id'])
    continue
   selected_cat=json.loads((base/'catalogue-v2.json').read_text()) if profile_path.name in {'y5-storage-candidate.json','er701-integrated-candidate.json'} else cat
   if profile_path.name=='e5-cellular-candidate.json':selected_cat=json.loads((base/'catalogue-v3.json').read_text())
   if 'catalogue' in profile:selected_cat=json.loads(m.profile_catalogue(profile).read_text())
   report=m.resolve(selected_cat,profile,{}, {'kernel_release':'fixture','modules':[]})
   self.assertEqual(set(report['features']),set(selected_cat['features']))
   contracts=copy.deepcopy(report['board-contracts'])
   if 'wireless-calibration' in contracts:
    calibration=contracts['wireless-calibration']
    self.assertFalse(calibration.pop('configuration-requirements-met'))
    self.assertTrue(all(value=='n' for value in calibration.pop('observed-config').values()))
    self.assertEqual(set(calibration.pop('required-config')),{'CONFIG_FW_LOADER','CONFIG_FW_LOADER_USER_HELPER','CONFIG_FW_LOADER_USER_HELPER_FALLBACK'})
   self.assertEqual(contracts,profile['board-contracts'])
   self.assertFalse(report['hardware-qualified'])
 def test_declared_catalogue_identity_is_enforced(self):
  path=p.parents[1]/'features/catalogue.json'
  profile={'catalogue':{'file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}}
  self.assertEqual(m.profile_catalogue(profile),path)
  with self.assertRaisesRegex(ValueError,'identity differs'):
   m.profile_catalogue(profile,p.parents[1]/'features/catalogue-v3.json')
  for name in ['../catalogue.json','/catalogue.json','catalogue-v0.json']:
   bad=copy.deepcopy(profile);bad['catalogue']['file']=name
   with self.assertRaises(ValueError):m.profile_catalogue(bad)
 def test_frozen_profile_keeps_published_bytes_and_feature_snapshot(self):
  root=p.parents[4];base=p.parents[1]/'features'
  frozen=base/'profiles/e5-platform-alpha-1.json'
  manifest=json.loads((root/'platform/kernel/mt6890/cohorts/e5-alpha-1.json').read_text())
  self.assertEqual(hashlib.sha256(frozen.read_bytes()).hexdigest(),manifest['artifacts']['alpha-profile.json'])
  profile=json.loads(frozen.read_text());self.assertEqual(set(profile['features']),set(manifest['features']['features']))
  self.assertNotIn('wireless-mt7996',profile['features'])
  # Regeneration against a newer catalogue remains strictly refused. The
  # frozen manifest/profile use their captured, hash-pinned feature inventory.
  with self.assertRaisesRegex(ValueError,'explicitly select every catalogue feature'):
   m.resolve(json.loads((base/'catalogue.json').read_text()),profile,{}, {'kernel_release':'fixture','modules':[]})
 def test_native_ppe_requires_complete_common_feature_and_excludes_other_owners(self):
  cat=json.loads((p.parents[1]/'features/catalogue.json').read_text())
  cat['features']={'native-ppe':cat['features']['native-ppe']}
  for soc in ('mt6890','mt6990'):
   profile={'device':'fixture','soc':soc,'features':{'native-ppe':{'selection':'selected'}}}
   implementation=cat['features']['native-ppe']['implementations'][soc]
   config={row['symbol']:'y' for row in implementation['components']}
   result=m.resolve(cat,profile,config,{'kernel_release':'fixture','modules':[]})['features']['native-ppe']
   self.assertTrue(result['configuration-requirements-met'])
   self.assertEqual(result['state'],'built-in')
   self.assertIn('ethtool',str(result['userspace-interfaces']))
   for other in implementation['exclusive-config-symbols']:
    with self.assertRaisesRegex(ValueError,'competing feature providers'):
     m.resolve(cat,profile,{**config,other:'y'},{'kernel_release':'fixture','modules':[]})
   config['CONFIG_MTK_PPE_NATIVE_MED']='n'
   self.assertFalse(m.resolve(cat,profile,config,{'kernel_release':'fixture','modules':[]})['features']['native-ppe']['configuration-requirements-met'])
   config['CONFIG_MTK_PPE_NATIVE_ETH']='n';profile['features']['native-ppe']['selection']='not-selected'
   self.assertEqual(m.resolve(cat,profile,config,{'kernel_release':'fixture','modules':[]})['features']['native-ppe']['state'],'not-selected')
 def test_input_framework_can_be_modular(self):
  cat=json.loads((p.parents[1]/'features/catalogue.json').read_text())
  cat['features']={'physical-keys':cat['features']['physical-keys']}
  profile={'device':'board','soc':'mt6990','features':{'physical-keys':{'selection':'selected'}}}
  modules=[{'name':n,'path':n+'.ko','sha256':'a'*64,'depends':(['input_core'] if n=='evdev' else [])} for n in ['input_core','evdev']]
  rows=m.resolve(cat,profile,{'CONFIG_INPUT':'m','CONFIG_INPUT_EVDEV':'m'},{'kernel_release':'fixture','modules':modules})
  self.assertTrue(rows['features']['physical-keys']['configuration-requirements-met'])
  self.assertEqual(len(rows['features']['physical-keys']['required-modules']),2)
 def test_multicolor_module_closure_does_not_imply_rgb_controller_support(self):
  cat=json.loads((p.parents[1]/'features/catalogue.json').read_text())
  names=['leds-multicolor','leds-group-multicolor','led-strip','numeric-display']
  cat['features']={n:cat['features'][n] for n in names}
  profile={'device':'board','soc':'mt6890','features':{n:{'selection':'selected','alpha-required':False} for n in names}}
  modules=[{'name':'led_class_multicolor','path':'led-class-multicolor.ko','sha256':'a'*64,'depends':[]}, {'name':'leds_group_multicolor','path':'leds-group-multicolor.ko','sha256':'b'*64,'depends':['led_class_multicolor']}]
  config={'CONFIG_LEDS_CLASS_MULTICOLOR':'m','CONFIG_LEDS_GROUP_MULTICOLOR':'m','CONFIG_AUXDISPLAY':'y'}
  rows=m.resolve(cat,profile,config,{'kernel_release':'fixture','modules':modules})['features']
  self.assertEqual(len(rows['leds-group-multicolor']['required-modules']),2)
  self.assertTrue(rows['leds-multicolor']['configuration-requirements-met'])
  for name in ['led-strip','numeric-display']:
   self.assertFalse(rows[name]['configuration-requirements-met'])
   self.assertTrue(rows[name]['limitations'])
   self.assertFalse(rows[name]['alpha-required'])
  modules.pop()
  with self.assertRaisesRegex(ValueError,'module absent'):m.resolve(cat,profile,config,{'kernel_release':'fixture','modules':modules})

if __name__=='__main__':unittest.main()
