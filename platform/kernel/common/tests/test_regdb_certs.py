import importlib.util
from pathlib import Path
import unittest
p=Path(__file__).resolve().parents[1]/'tools/export-regdb-certs.py'
s=importlib.util.spec_from_file_location('certs',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class Certificates(unittest.TestCase):
 def test_literal(self):self.assertEqual(m.certificate(b'/* public */ 0x30, 0x02, 0x05, 0x00,'),b'\x30\x02\x05\x00')
 def test_truncated(self):
  with self.assertRaises(ValueError):m.certificate(b'0x30,0x82,0x01,0x00')
 def test_nonliteral(self):
  with self.assertRaises(ValueError):m.certificate(b'0x30,0x00; malicious()')
 def test_indefinite(self):
  with self.assertRaises(ValueError):m.certificate(b'0x30,0x80,0x00,0x00')
if __name__=='__main__':unittest.main()
