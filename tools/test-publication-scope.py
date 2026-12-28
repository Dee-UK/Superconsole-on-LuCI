#!/usr/bin/env python3
"""Check publication closure without publishing the synthetic unsafe fixture."""
import contextlib
import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
p=Path(__file__).with_name('check-publication.py');spec=importlib.util.spec_from_file_location('publication',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class Scope(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);m.ROOT=self.root
  self.git('init','-q');self.git('config','user.name','Publication test');self.git('config','user.email','fixture@example.test')
  self.good=self.commit('good.txt','safe\n')
  self.git('branch','good',self.good)
  # Construct a synthetic global address only in this disposable test repo.
  self.bad=self.commit('unsafe.txt','.'.join(str(n) for n in [8,8,4,4])+'\n')
  self.git('branch','other',self.bad);self.git('checkout','-q','good')
 def git(self,*args):return subprocess.run(['git','-C',str(self.root),*args],check=True,capture_output=True).stdout.decode().strip()
 def commit(self,name,text):
  (self.root/name).write_text(text);self.git('add',name);self.git('commit','-qm','fixture');return self.git('rev-parse','HEAD')
 def scan(self,revs=None,all_refs=False):
  with contextlib.redirect_stdout(io.StringIO()):return m.main(revs,all_refs)
 def test_commit_addresses(self):
  self.git('config','user.email','123+reviewer'+'@users.noreply.github.com')
  clean=self.commit('alias.txt','clean')
  self.assertEqual(self.scan([clean]),0)
  self.git('config','user.email','reviewer'+'@'+'example.org')
  private=self.commit('contact.txt','clean')
  self.assertEqual(self.scan([private]),1)
 def test_unrelated_branch_not_published(self):self.assertEqual(self.scan([self.good]),0)
 def test_explicit_all_refs_still_detects(self):self.assertEqual(self.scan(all_refs=True),1)
 def test_non_head_bad_ref_detected(self):self.assertEqual(self.scan([self.bad]),1)
 def test_multiple_sources(self):self.assertEqual(self.scan([self.good,self.bad]),1)
 def test_entire_parent_history(self):
  self.git('checkout','-q','other');self.git('rm','unsafe.txt');self.git('commit','-qm','remove fixture')
  self.assertEqual(self.scan([self.git('rev-parse','HEAD')]),1)
 def test_revision_option_injection_refused(self):
  with self.assertRaises(ValueError):self.scan(['--all'])

 def test_batch_bytes_match_direct_git_and_skip_nonblobs(self):
  payload=b'first\nsecond\x00third\n'
  binary=self.root/'binary.dat';binary.write_bytes(payload)
  self.git('add',binary.name);self.git('commit','-qm','binary fixture')
  objects=[(self.git('rev-parse','HEAD:binary.dat'),'binary.dat'),
           (self.git('rev-parse','HEAD^{tree}'),'tree'),
           (self.git('rev-parse','HEAD'),'commit'),
           (self.git('rev-parse','HEAD:good.txt'),'good.txt')]
  observed=list(m.blob_contents(objects))
  self.assertEqual([(sha,path) for sha,path,_ in observed],[objects[0],objects[3]])
  for sha,path,data in observed:
   direct=subprocess.run(['git','-C',str(self.root),'cat-file','-p',sha],check=True,capture_output=True).stdout
   self.assertEqual(data,direct,path)
  self.assertEqual(observed[0][2],payload)
  self.assertEqual(self.scan([self.git('rev-parse','HEAD')]),1)

 def test_missing_batch_object_refused(self):
  with self.assertRaises(ValueError):list(m.blob_contents([('f'*40,'missing')]))

 def test_sensitive_fixture_still_refused_with_exact_exception_only(self):
  import hashlib,json
  text=':'.join('%02x'%n for n in [0,17,34,51,68,85])+'\n'
  revision=self.commit('address.txt',text)
  self.assertEqual(self.scan([revision]),1)
  blob=self.git('rev-parse',revision+':address.txt')
  tools=self.root/'tools';tools.mkdir()
  exceptions=tools/'publication-exceptions.json'
  pin={'blob':blob,'kind':'MAC address','value_sha256':hashlib.sha256(text.strip().encode()).hexdigest()}
  exceptions.write_text(json.dumps({'exceptions':[pin]}))
  self.assertEqual(self.scan([revision]),0)
  self.commit('address.txt',text+'changed context\n')
  self.assertEqual(self.scan([self.git('rev-parse','HEAD')]),1)

 def hook(self,objects):
  tools=self.root/'tools';tools.mkdir()
  (tools/'check-publication.py').write_bytes(p.read_bytes())
  (tools/'check-architecture.py').write_text("from pathlib import Path\nPath('architecture.log').write_text('checked')\n")
  for name in ['test-kernel-contracts.sh','test-contract.sh','test-engine.sh']:
   (tools/name).write_text('echo reached >> stages.log\n')
  lines=''.join('local '+obj+' refs/heads/test'+str(i)+' '+'0'*40+'\n' for i,obj in enumerate(objects))
  return subprocess.run(['sh',str(p.parent.parent/'.githooks/pre-push')],cwd=self.root,
                        input=lines,text=True,capture_output=True)

 def test_hook_combines_identical_branch_main_sources_once(self):
  result=self.hook([self.good,self.good])
  self.assertEqual(result.returncode,0,result.stderr)
  self.assertEqual(result.stdout.count('blobs scanned'),1)
  self.assertTrue((self.root/'architecture.log').exists())
  self.assertFalse((self.root/'stages.log').exists())

 def test_hook_still_refuses_unsafe_non_head_source_before_later_checks(self):
  result=self.hook([self.good,self.bad])
  self.assertEqual(result.returncode,1,result.stderr)
  self.assertIn('FINDING',result.stdout)
  self.assertTrue((self.root/'architecture.log').exists())
  self.assertFalse((self.root/'stages.log').exists())

 def test_hook_deletions_have_no_source_history_but_keep_other_checks(self):
  result=self.hook(['0'*40])
  self.assertEqual(result.returncode,0,result.stderr)
  self.assertNotIn('blobs scanned',result.stdout)
  self.assertTrue((self.root/'architecture.log').exists())
  self.assertFalse((self.root/'stages.log').exists())
if __name__=='__main__':unittest.main()
