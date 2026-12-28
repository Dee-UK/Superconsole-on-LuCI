import hashlib
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

BASE=Path(__file__).resolve().parents[1]/'tools'
empty=runpy.run_path(str(BASE/'prepare-empty-initramfs.py'))['empty_newc']
records=runpy.run_path(str(BASE/'prepare-ubi-bootstrap.py'))['records']

class EmptyDiagnostic(unittest.TestCase):
 def test_deterministic_empty_archive(self):
  raw=empty();self.assertEqual(raw,empty());self.assertEqual(len(raw)%512,0)
  self.assertEqual(records(raw),[]);self.assertTrue(raw.startswith(b'070701'))
 def test_cli_receipt_and_refuse_overwrite(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);out=root/'empty.cpio';receipt=root/'receipt.json'
   cmd=[sys.executable,'-I',str(BASE/'prepare-empty-initramfs.py'),'--output',str(out),'--receipt',str(receipt)]
   subprocess.run(cmd,check=True,capture_output=True)
   import json
   r=json.loads(receipt.read_text());self.assertEqual(r['sha256'],hashlib.sha256(out.read_bytes()).hexdigest());self.assertFalse(r['bootable-firmware'])
   previous=(out.read_bytes(),receipt.read_bytes())
   self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
   self.assertEqual((out.read_bytes(),receipt.read_bytes()),previous)

if __name__=='__main__':unittest.main()
