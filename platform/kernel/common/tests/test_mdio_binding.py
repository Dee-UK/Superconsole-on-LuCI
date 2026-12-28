import copy
from pathlib import Path
import runpy
import unittest

BASE = Path(__file__).resolve().parents[1]
check = runpy.run_path(str(BASE/'tools/check-mdio-binding.py'))['check']
MAC='/ethernet/mac@0'; PHY='/ethernet/mdio/phy@1'


class NativeMDIO(unittest.TestCase):
    def setUp(self):
        self.contract={'version':1,'mac':MAC,'phy':PHY,'interface':'2500base-x',
            'address':1,'transport':'c45','required-config':{'CONFIG_REALTEK_PHY':'y'},
            'required-symbols':['native_match','native_probe','c45_features']}
        self.tree={MAC:{'phy-handle':b'\0\0\0\7','phy-mode':b'2500base-x\0'},
            PHY:{'phandle':b'\0\0\0\7','reg':b'\0\0\0\1','compatible':b'ethernet-phy-ieee802.3-c45\0'}}
        self.config={'CONFIG_REALTEK_PHY':'y'}
        self.symbols='\n'.join('ffffffc000001000 T '+n for n in self.contract['required-symbols'])
    def run_check(self):
        return check(self.tree,self.contract,self.config,self.symbols)
    def test_declared_c45_and_linked_prerequisites(self):
        r=self.run_check();self.assertEqual(r['transport'],'c45');self.assertFalse(r['runtime-binding-proven'])
    def test_fixed_id_c22_cannot_select_native_c45(self):
        self.tree[PHY]['compatible']=b'ethernet-phy-id001c.c849\0'
        with self.assertRaisesRegex(ValueError,'fixed-ID C22'):self.run_check()
    def test_mac_interface_must_match(self):
        self.tree[MAC]['phy-mode']=b'sgmii\0'
        with self.assertRaisesRegex(ValueError,'interface'):self.run_check()
    def test_handle_address_and_disabled_parent(self):
        original=copy.deepcopy(self.tree)
        for node,key,value in [(MAC,'phy-handle',b'\0\0\0\6'),(PHY,'reg',b'\0\0\0\2'),('/ethernet','status',b'disabled\0')]:
            self.tree=copy.deepcopy(original);self.tree.setdefault(node,{})[key]=value
            with self.assertRaises(ValueError):self.run_check()
    def test_missing_provider_is_not_binding_proof(self):
        self.symbols=self.symbols.replace('c45_features','wrong_provider')
        with self.assertRaisesRegex(ValueError,'not linked'):self.run_check()
    def test_missing_driver_selection_rejected(self):
        self.config={}
        with self.assertRaisesRegex(ValueError,'configuration'):self.run_check()


if __name__=='__main__':unittest.main()
