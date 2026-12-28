#!/usr/bin/env python3
"""Canonical release packaging must preserve bytes and reject undeclared inputs."""
import hashlib
import io
from pathlib import Path
import runpy
import tarfile
import tempfile
import unittest

API=runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/package-cohort.py'))
sha=lambda raw:hashlib.sha256(raw).hexdigest()


class Packaging(unittest.TestCase):
    def test_repeat_metadata_and_unmodified_payloads(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();a=root/'first.tar';b=root/'second.tar';data={'test.txt':b'owned fixture\n','second.txt':b'next\n'}
            API['archive'](a,data);API['archive'](b,dict(reversed(list(data.items()))))
            self.assertEqual(a.read_bytes(),b.read_bytes())
            with tarfile.open(a) as t:
                self.assertEqual(t.getnames(),['cohort','cohort/second.txt','cohort/test.txt'])
                for member in t:
                    self.assertEqual((member.uid,member.gid,member.mtime,member.uname,member.gname),(0,0,0,'',''))
                    if member.isfile():self.assertEqual(t.extractfile(member).read(),data[Path(member.name).name])
            with self.assertRaises(FileExistsError):API['archive'](a,data)

    def test_excluded_log_still_verified_and_unknown_input_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();(root/'payload.txt').write_bytes(b'payload');(root/'native.log').write_bytes(b'raw compiler log')
            h=sha(b'payload');sums=(h+'  payload.txt\n').encode();expected={'payload.txt':h,'SHA256SUMS':sha(sums)};excluded={'native.log':sha(b'raw compiler log')}
            self.assertEqual(API['payloads'](root,expected,excluded),{'payload.txt':b'payload','SHA256SUMS':sums})
            (root/'native.log').write_bytes(b'changed')
            with self.assertRaises(ValueError):API['payloads'](root,expected,excluded)
            (root/'native.log').write_bytes(b'raw compiler log');(root/'unknown.txt').write_bytes(b'unknown')
            with self.assertRaises(ValueError):API['payloads'](root,expected,excluded)
            (root/'unknown.txt').unlink();(root/'payload.txt').unlink();(root/'payload.txt').symlink_to(root/'native.log')
            with self.assertRaises(ValueError):API['payloads'](root,expected,excluded)

    def test_unsafe_name_or_hidden_declared_payload_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            with self.assertRaises(ValueError):API['archive'](root/'unsafe.tar',{'../outside':b'bad'})
            self.assertFalse((root/'unsafe.tar').exists())
            with self.assertRaises(ValueError):API['payloads'](root,{'a':sha(b'')},{'a':sha(b'')})


if __name__=='__main__':unittest.main()
