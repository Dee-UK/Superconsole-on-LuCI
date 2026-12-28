import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
p=Path(__file__).resolve().parents[1]/'recipe/wire-gpio-buttons.py'
s=importlib.util.spec_from_file_location('buttons',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class Buttons(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name).resolve();m.BASE=self.root
  self.tree=self.root/'tree';self.tree.mkdir();(self.tree/'drivers').mkdir();self.source=self.root/'source.c';self.source.write_bytes(b'/* GPL fixture */\n')
  parents={'drivers/Kconfig':b'menu "keys"\nendif\n','drivers/Makefile':b'# parent\n'}
  for n,b in parents.items():(self.tree/n).write_bytes(b)
  lock={'parents':{n:hashlib.sha256(b).hexdigest() for n,b in parents.items()},'source':{'sha256':hashlib.sha256(self.source.read_bytes()).hexdigest()},'destination':'drivers/button.c'}
  (self.root/'buttons-source.lock.json').write_text(json.dumps(lock));self.receipt=self.root/'receipt.json'
 def test_wire(self):
  m.wire(self.tree,self.source,self.receipt);self.assertEqual((self.tree/'drivers/button.c').read_bytes(),self.source.read_bytes());self.assertIn('KEYBOARD_GPIO_POLLED = n',(self.tree/'drivers/Kconfig').read_text())
 def test_late_parent_preflight(self):
  (self.tree/'drivers/Makefile').write_text('drift')
  with self.assertRaises(ValueError):m.wire(self.tree,self.source,self.receipt)
  self.assertFalse((self.tree/'drivers/button.c').exists());self.assertNotIn('HOTPLUG',(self.tree/'drivers/Kconfig').read_text())
 def test_donor_drift(self):
  self.source.write_text('wrong')
  with self.assertRaises(ValueError):m.wire(self.tree,self.source,self.receipt)
 def test_repeat(self):
  m.wire(self.tree,self.source,self.receipt)
  with self.assertRaises(ValueError):m.wire(self.tree,self.source,self.receipt)
if __name__=='__main__':unittest.main()
