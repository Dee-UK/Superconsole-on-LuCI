import importlib.util
import json
from pathlib import Path
import unittest
p=Path(__file__).resolve().parents[1]/'tools/summarize-hardware-inventory.py'
s=importlib.util.spec_from_file_location('inventory',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class Inventory(unittest.TestCase):
 def capture(self,rows):return ('SC_KERNEL_HARDWARE_INVENTORY\t1\n'+'\n'.join(rows)+'\nSC_KERNEL_HARDWARE_INVENTORY_END\t1\n').encode()
 def test_identity_not_exported(self):
  mac=':'.join(('00','11','22','33','44','55'));serial='unit-private-marker'
  raw=self.capture(['identity\t/sys/devices/soc0/serial_number\t'+serial,'mac-private\t/sys/class/net/eth0/address\t'+mac,'mac-private\t/sys/class/net/eth0/addr_assign_type\t1'])
  r=m.summarize(raw);text=json.dumps(r);self.assertNotIn(mac,text);self.assertNotIn(serial,text);self.assertEqual(r['network-assignment']['eth0']['addr_assign_type'],'1')
 def test_unavailable_not_zero(self):
  r=m.summarize(self.capture(['thermal\t/sys/class/thermal/thermal_zone0/temp\t<unavailable>']))
  self.assertFalse(r['temperature-readability'][0]['available'])
 def test_no_fitted_display_inferred(self):
  r=m.summarize(self.capture(['led\t/sys/class/leds/status/max_brightness\t255']))
  self.assertFalse(r['numeric-display-instance-observed']);self.assertFalse(r['hardware-controls-exercised'])
 def test_truncation(self):
  with self.assertRaises(ValueError):m.summarize(b'SC_KERNEL_HARDWARE_INVENTORY\t1\n')
if __name__=='__main__':unittest.main()
