import os
from pathlib import Path
import subprocess
import tempfile
import unittest
BASE=Path(__file__).resolve().parents[1]
PROFILE=BASE.parent/'mt6890/config/e5-ubi-bootstrap.profile'
class BootPolicy(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.sys=Path(self.temp.name)
  self.values={'class/mtd/mtd29/name':'rootfs_a','class/mtd/mtd29/offset':'325058560','class/mtd/mtd29/size':'67108864','class/mtd/mtd29/erasesize':'262144','class/mtd/mtd29/writesize':'4096','class/ubi/ubi0/mtd_num':'29','class/ubi/ubi0/ro_mode':'1','class/ubi/ubi0_0/name':'rootfs','class/ubi/ubi0_0/type':'static','class/ubi/ubi0_0/skip_crc_check':'0','class/ubi/ubi0_0/crc_checked':'0','class/ubi/ubi0_0/upd_marker':'0','class/ubi/ubi0_0/corrupted':'0','class/ubi/ubi0_0/data_bytes':'18000000','class/ubi/ubi0_1/name':'rootfs_data','class/ubi/ubi0_1/type':'dynamic'}
  self.values.update({f'class/mtd/mtd{i}/flags':'0' for i in range(50)})
  for n,v in self.values.items():self.write(n,v)
 def write(self,n,v):
  p=self.sys/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(v+'\n')
 def check(self,fn):
  return subprocess.run(['sh','-c','. "$1"; . "$2"; KB_SYS=$3; '+fn,'test',str(PROFILE),str(BASE/'bootstrap/ubi-policy.sh'),str(self.sys)],capture_output=True).returncode
 def test_read_then_crc(self):
  self.assertEqual(self.check('kb_before_read'),0);self.assertNotEqual(self.check('kb_after_read'),0)
  self.write('class/ubi/ubi0_0/crc_checked','1');self.assertEqual(self.check('kb_after_read'),0)
 def test_static_integrity_faults(self):
  for n,v in [('type','dynamic'),('skip_crc_check','1'),('upd_marker','1'),('corrupted','1'),('data_bytes','0'),('data_bytes','35045377'),('data_bytes','invalid')]:
   with self.subTest(n=n):
    path='class/ubi/ubi0_0/'+n;self.write(path,v);self.assertNotEqual(self.check('kb_before_read'),0);self.write(path,self.values[path])
 def test_geometry_and_protection(self):
  for n,v in [('class/mtd/mtd29/offset','0'),('class/mtd/mtd28/flags','1024'),('class/ubi/ubi0/ro_mode','0'),('class/ubi/ubi0/mtd_num','28')]:
   with self.subTest(n=n):
    self.write(n,v);self.assertNotEqual(self.check('kb_before_read'),0);self.write(n,self.values[n])
 def test_armed_root_only(self):
  self.write('class/mtd/mtd29/flags','1024');self.assertEqual(self.check('kb_flags armed'),0);self.assertNotEqual(self.check('kb_flags initial'),0)
  self.write('class/mtd/mtd28/flags','1024');self.assertNotEqual(self.check('kb_flags armed'),0)
 def test_missing_crc_attr(self):
  (self.sys/'class/ubi/ubi0_0/skip_crc_check').unlink();self.assertNotEqual(self.check('kb_before_read'),0)
 def test_unexpected_ubi(self):
  (self.sys/'class/ubi/ubi1').mkdir();self.assertNotEqual(self.check('kb_before_read'),0)
if __name__=='__main__':unittest.main()
