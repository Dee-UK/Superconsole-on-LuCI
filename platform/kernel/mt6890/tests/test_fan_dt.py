import copy
import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest
p=Path(__file__).resolve().parents[1]/'tools/prepare-fan-dt.py'
s=importlib.util.spec_from_file_location('dt',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def fdt(nodes):
 names=bytearray();body=bytearray();pack=lambda n:struct.pack('>I',n)
 def text(t):
  b=t.encode()+b'\0';return b+b'\0'*((-len(b))%4)
 body+=pack(1)+text('')
 for name,props in nodes.items():
  if name:body+=pack(1)+text(name)
  for k,v in props.items():
   off=len(names);names.extend(k.encode()+b'\0');body+=pack(3)+pack(len(v))+pack(off)+v+b'\0'*((-len(v))%4)
  if name:body+=pack(2)
 body+=pack(2)+pack(9);offset=56;total=offset+len(body)+len(names)
 return struct.pack('>10I',0xd00dfeed,total,offset,offset+len(body),40,17,16,0,len(names),len(body))+b'\0'*16+body+names
class FanDT(unittest.TestCase):
 def setUp(self):
  i=lambda n:struct.pack('>I',n)
  self.base={'pwm@10048000':{'#pwm-cells':i(2)},'pinctrl@10005000':{'phandle':i(2)},'ethernet@11021000':{'status':b'disable\0'}}
  self.after=copy.deepcopy(self.base);self.after['pwm@10048000']['phandle']=i(7)
  self.after['regulator-fan']={'compatible':b'regulator-fixed\0','regulator-name':b'fan-power\0','gpio':i(2)+i(9)+i(0),'enable-active-high':b'','regulator-boot-on':b'','status':b'okay\0','phandle':i(8)}
  self.after['fan']={'compatible':b'pwm-fan\0','pwms':i(7)+i(3)+i(1000000),'#cooling-cells':i(2),'status':b'okay\0','fan-supply':i(8),'cooling-levels':i(255)}
 def check(self):m.validate(fdt(self.base),fdt(self.after))
 def test_native_full_output_startup(self):self.check()
 def test_wrong_supply_line_polarity_voltage_or_default_refused(self):
  for node,key,value in [('regulator-fan','gpio',struct.pack('>III',2,277,0)),('regulator-fan','gpio',struct.pack('>III',2,9,1)),('regulator-fan','regulator-min-microvolt',struct.pack('>I',5000000)),('fan','cooling-levels',struct.pack('>I',0)),('fan','fan-supply',struct.pack('>I',9)),('fan','status',b'disabled\0')]:
   with self.subTest(node=node,key=key):
    old=copy.deepcopy(self.after);self.after[node][key]=value
    with self.assertRaises(ValueError):self.check()
    self.after=old
 def test_existing_pin_owner_or_active_legacy_rgmii_refused(self):
  self.base['consumer']={'enable-gpios':struct.pack('>III',2,9,0)};self.after['consumer']=dict(self.base['consumer'])
  with self.assertRaises(ValueError):self.check()
  del self.base['consumer'];del self.after['consumer'];self.base['ethernet@11021000']['status']=b'okay\0';self.after['ethernet@11021000']['status']=b'okay\0'
  with self.assertRaises(ValueError):self.check()
 def test_unrelated_change(self):
  self.after['pwm@10048000']['clock-frequency']=b'new'
  with self.assertRaises(ValueError):self.check()
 def test_corrupt_size(self):
  with self.assertRaises(ValueError):m.properties(fdt(self.base)[:-1])
 def test_exact_source_proof_is_required(self):
  proof=m.BASE.parents[2]/'qualification/kernel/evidence/e5-fan-source-binding-20261127.json'
  self.assertEqual(m.source_binding(proof)['line-derived'],9)
  with tempfile.TemporaryDirectory() as tmp:
   bad=Path(tmp)/'proof.json';bad.write_bytes(proof.read_bytes()+b'changed')
   with self.assertRaises(ValueError):m.source_binding(bad)
if __name__=='__main__':unittest.main()
