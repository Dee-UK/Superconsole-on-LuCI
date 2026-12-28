#!/usr/bin/env python3
import importlib.util
import io
from pathlib import Path
import tarfile
import tempfile
import unittest
spec=importlib.util.spec_from_file_location('mt6990_prepare',Path(__file__).resolve().parents[3]/'mt6990/recipe/prepare-source.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class FreshExtraction(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name).resolve();self.tree=self.root/'source';self.archive=self.root/'input.tar.xz'
    def archive_of(self,rows):
        with tarfile.open(self.archive,'w:xz') as tar:
            for name,kind,data,mode in rows:
                info=tarfile.TarInfo(name);info.mode=mode
                if kind=='file':info.size=len(data);tar.addfile(info,io.BytesIO(data))
                elif kind=='symlink':info.type=tarfile.SYMTYPE;info.linkname=data;tar.addfile(info)
                elif kind=='hardlink':info.type=tarfile.LNKTYPE;info.linkname=data;tar.addfile(info)
                elif kind=='fifo':info.type=tarfile.FIFOTYPE;tar.addfile(info)
    def test_normalized_modes_and_internal_symlink(self):
        self.archive_of([('linux/a.c','file',b'source',0o664),('linux/run','file',b'execute',0o775),('linux/sub/link','symlink','../a.c',0o777)])
        m.extract_pristine(self.archive,self.tree,'linux/');self.assertEqual((self.tree/'a.c').stat().st_mode&0o777,0o644);self.assertEqual((self.tree/'run').stat().st_mode&0o777,0o755);self.assertEqual((self.tree/'sub/link').read_bytes(),b'source')
    def test_existing_tree_never_overwritten(self):
        self.tree.mkdir();(self.tree/'keep').write_bytes(b'keep')
        with self.assertRaises(ValueError):m.extract_pristine(self.archive,self.tree,'linux/')
        self.assertEqual((self.tree/'keep').read_bytes(),b'keep')
    def test_traversal_and_special_entries(self):
        for name,kind,data,mode in [('linux/../escape','file',b'bad',0o644),('/absolute','file',b'bad',0o644),('other/file','file',b'bad',0o644),('linux/link','symlink','../../escape',0o777),('linux/link','symlink','/absolute',0o777),('linux/link','hardlink','linux/elsewhere',0o644),('linux/fifo','fifo','',0o644),('linux/suid','file',b'bad',0o4755)]:
            with self.subTest(name=name,kind=kind):
                self.archive_of([(name,kind,data,mode)])
                target=self.root/('output-'+str(len(list(self.root.iterdir()))))
                with self.assertRaises(ValueError):m.extract_pristine(self.archive,target,'linux/')
                self.assertFalse((self.root/'escape').exists())
    def test_duplicate_does_not_replace_first(self):
        self.archive_of([('linux/a','file',b'first',0o644),('linux/a','file',b'second',0o644)])
        with self.assertRaises(ValueError):m.extract_pristine(self.archive,self.tree,'linux/')
        self.assertEqual((self.tree/'a').read_bytes(),b'first')
    def test_symlink_parent_does_not_redirect(self):
        self.archive_of([('linux/real/keep','file',b'keep',0o644),('linux/alias','symlink','real',0o777),('linux/alias/keep','file',b'bad',0o644)])
        with self.assertRaises(ValueError):m.extract_pristine(self.archive,self.tree,'linux/')
        self.assertEqual((self.tree/'real/keep').read_bytes(),b'keep')
if __name__=='__main__':unittest.main()
