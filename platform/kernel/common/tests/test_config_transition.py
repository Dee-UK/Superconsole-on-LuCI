from pathlib import Path
import runpy
import unittest
m=runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/verify-config-transition.py'))

class ConfigTransition(unittest.TestCase):
 def setUp(self):
  self.before={'CONFIG_DRIVER':'y','CONFIG_MODVERSIONS':'n','CONFIG_LOCALVERSION':'"-old"'}
  self.after={**self.before,'CONFIG_MODVERSIONS':'y','CONFIG_LOCALVERSION':'"-new"','CONFIG_BASIC_MODVERSIONS':'y'}
  self.policy={'CONFIG_MODVERSIONS':'y','CONFIG_LOCALVERSION':'"-new"','CONFIG_UNUSED':'n'}
  self.derived={'CONFIG_BASIC_MODVERSIONS':'y'}
 def verify(self):return m['verify'](self.before,self.after,self.policy,self.derived)
 def test_explicit_and_derived_only(self):self.assertEqual(len(self.verify()),3)
 def test_unknown_drift_refused(self):
  self.after['CONFIG_OTHER_DRIVER']='y'
  with self.assertRaisesRegex(ValueError,'undeclared'):self.verify()
 def test_requested_positive_cannot_disappear(self):
  del self.after['CONFIG_MODVERSIONS']
  with self.assertRaisesRegex(ValueError,'not met'):self.verify()
 def test_unexpected_derived_value_refused(self):
  self.after['CONFIG_BASIC_MODVERSIONS']='m'
  with self.assertRaisesRegex(ValueError,'undeclared'):self.verify()
 def test_duplicate_and_overlap_refused(self):
  with self.assertRaises(ValueError):m['settings'](b'CONFIG_A=y\n# CONFIG_A is not set\n')
  self.derived['CONFIG_MODVERSIONS']='y'
  with self.assertRaises(ValueError):self.verify()

if __name__=='__main__':unittest.main()
