import importlib.util
from pathlib import Path
import tempfile
import unittest
spec=importlib.util.spec_from_file_location('config',Path(__file__).resolve().parents[1]/'tools/compose-config.py')
c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
class Config(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
    def file(self,n,s):
        p=self.root/n;p.write_text(s);return p
    def test_deterministic(self):
        a=self.file('a','CONFIG_Z=y\n');b=self.file('b','CONFIG_A="value"\n# CONFIG_N is not set\n')
        self.assertEqual(c.render(c.selections([a,b])),c.render(c.selections([b,a])))
    def test_conflict(self):
        a=self.file('a','CONFIG_TLS=y\n');b=self.file('b','# CONFIG_TLS is not set\n')
        with self.assertRaisesRegex(ValueError,'conflicting'):c.selections([a,b])
    def test_defconfig_loss(self):
        with self.assertRaisesRegex(ValueError,'changed required'):c.check({'CONFIG_TLS':'y'}, {'CONFIG_TLS':'n'})
    def test_unknown_assignment(self):
        with self.assertRaises(ValueError):c.selections([self.file('a','CONFIG_X=$(shell bad)\n')])
    def test_empty(self):
        with self.assertRaises(ValueError):c.selections([self.file('a','# empty\n')])
    def test_n_is_not_absence(self):
        with self.assertRaises(ValueError):c.check({'CONFIG_X':'n'},{})
if __name__=='__main__':unittest.main()
