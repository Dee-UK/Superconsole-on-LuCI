import copy
from pathlib import Path
import runpy
import unittest

m = runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/prepare-identity-dt.py'))
FIELDS = {'bridge':'macbr','wifi-2ghz':'mac24g','wifi-5ghz':'mac5g'}
FACTORY = "option macbr '020000000010'\noption mac24g '020000000027'\noption mac5g '020000000083'\n"

class Identity(unittest.TestCase):
    def setUp(self):
        self.records = m['factory'](FACTORY,FIELDS)
        self.profile = {'version':1,'ethernet-policy':'domain-separated-local-v1',
            'ethernet-nodes':['/ethernet/mac@0','/ethernet/mac@1'],
            'wireless-nodes':{'wifi-2ghz':{'path':'/wifi','property':'eeprom','size':10,'mac-offset':4}}}
        self.before = {'/ethernet/mac@0':{},'/ethernet/mac@1':{},'/wifi':{'eeprom':b'head'+self.records['wifi-2ghz']}}
    def test_stable_separate_and_local(self):
        a=m['allocation'](self.profile,self.records,self.before)
        self.assertEqual(a,m['allocation'](self.profile,self.records,self.before))
        self.assertEqual(len(set(a.values())),2)
        self.assertTrue(all(v[0]&3==2 for v in a.values()))
        other=dict(self.records);other['bridge']=m['mac']('020000000011')
        self.assertFalse(set(a.values()) & set(m['allocation'](self.profile,other,self.before).values()))
    def test_invalid_and_ambiguous_records(self):
        for text in [FACTORY+"option macbr '020000000010'",FACTORY.replace('020000000010','010000000010'),FACTORY.replace('020000000010','000000000000'),FACTORY.replace('020000000010','020000000027'),FACTORY.replace('020000000010','garbage')]:
            with self.assertRaises(ValueError):m['factory'](text,FIELDS)
    def test_calibration_must_match_role(self):
        self.before['/wifi']['eeprom']=b'head'+self.records['wifi-5ghz']
        with self.assertRaises(ValueError):m['allocation'](self.profile,self.records,self.before)
    def test_existing_binding_never_overwritten(self):
        for name in ('mac-address','local-mac-address','nvmem-cells'):
            before=copy.deepcopy(self.before);before['/ethernet/mac@0'][name]=b'data'
            with self.assertRaises(ValueError):m['allocation'](self.profile,self.records,before)
    def test_semantic_preservation(self):
        a=m['allocation'](self.profile,self.records,self.before);after=copy.deepcopy(self.before)
        for p,v in a.items():after[p].update({'mac-address':v,'local-mac-address':v})
        m['validate'](self.before,after,a)
        after['/wifi']['eeprom']=b'altered'
        with self.assertRaises(ValueError):m['validate'](self.before,after,a)
    def test_policy_and_paths_fail_closed(self):
        for key,value in [('ethernet-policy','offsets'),('ethernet-nodes',['/missing']),('ethernet-nodes',[]),('ethernet-nodes',['/ethernet/mac@0']*2)]:
            p=copy.deepcopy(self.profile);p[key]=value
            with self.assertRaises(ValueError):m['allocation'](p,self.records,self.before)

if __name__=='__main__':unittest.main()
