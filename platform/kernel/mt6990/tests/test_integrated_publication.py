#!/usr/bin/env python3
"""Legitimate worktrees share source identity; payload and repository drift cannot."""
import copy
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest

API=runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/publish-integrated.py'))


def spec():
    return {'source':{'branch':'candidate','commit':'1'*40,'tree':'2'*40,'dirty':False,
        'repository':{'common_dir':'/authoritative/.git','origin':'https://example.invalid/private.git','path':'/worktrees/one'}},
        'profile_sha256':'a'*64,'recipe_sha256':'b'*64,'env':'approved','inputs':[{'id':'source','sha256':'c'*64}],
        'env_vars':{},'resources':{'max_jobs':3}}


class Publication(unittest.TestCase):
    def test_repeat_stage_preserves_primary_excluded_log_without_shipping_it(self):
        pack=runpy.run_path(str(Path(__file__).resolve().parents[2]/'common/tools/package-cohort.py'))['payloads']
        sha=lambda raw:hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();first=root/'first';repeat=root/'repeat';first.mkdir();repeat.mkdir()
            for folder,log in [(first,b'primary log'),(repeat,b'different parallel ordering')]:
                (folder/'kernel.bin').write_bytes(b'identical payload');(folder/'native-compile.log').write_bytes(log)
            hashes={'kernel.bin':sha(b'identical payload')}
            for index,source in enumerate([first,repeat]):
                target=root/str(index);API['stage_inputs'](source,first,hashes,target)
                sums=''.join(h+'  '+n+'\n' for n,h in sorted(hashes.items())).encode()
                declared={**hashes,'SHA256SUMS':sha(sums)}
                packed=pack(target,declared,{'native-compile.log':sha(b'primary log')})
                self.assertNotIn('native-compile.log',packed)
                self.assertFalse((target/'SHA256SUMS').exists())
                self.assertEqual(packed['SHA256SUMS'],sums)
                self.assertEqual((target/'native-compile.log').read_bytes(),b'primary log')
                self.assertEqual((target/'kernel.bin').read_bytes(),b'identical payload')

    def test_distinct_worktree_labels_preserve_exact_repository_commit_tree_and_inputs(self):
        first=spec();repeat=copy.deepcopy(first);repeat['source']['branch']='repeat';repeat['source']['repository']['path']='/worktrees/two'
        before=copy.deepcopy(repeat);self.assertEqual(API['comparable'](first),API['comparable'](repeat));self.assertEqual(repeat,before)
        repeat['no_archive']=False;self.assertEqual(API['comparable'](first),API['comparable'](repeat))
        for section,key,value in [('source','commit','3'*40),('source','tree','4'*40),
                                  ('repository','common_dir','/foreign/.git'),('repository','origin','https://other.invalid/repo')]:
            changed=copy.deepcopy(repeat);target=changed['source']['repository'] if section=='repository' else changed['source'];target[key]=value
            with self.subTest(key=key):self.assertNotEqual(API['comparable'](first),API['comparable'](changed))
        for key,value in [('env','other'),('inputs',[]),('recipe_sha256','d'*64),('profile_sha256','e'*64),('resources',{'max_jobs':1})]:
            changed=copy.deepcopy(repeat);changed[key]=value
            with self.subTest(key=key):self.assertNotEqual(API['comparable'](first),API['comparable'](changed))

    def test_dirty_incomplete_unidentified_or_unarchived_source_refused(self):
        for change in ['dirty','tree','origin','extra','no_archive']:
            s=spec()
            if change=='dirty':s['source']['dirty']=True
            elif change=='tree':s['source']['tree']='short'
            elif change=='origin':s['source']['repository']['origin']=''
            elif change=='extra':s['source']['unreviewed']='field'
            else:s['no_archive']=True
            with self.subTest(change=change),self.assertRaises(ValueError):API['comparable'](s)

    def test_native_payload_hash_sidecar_extra_and_archive_state_refused(self):
        sha=lambda raw:hashlib.sha256(raw).hexdigest()
        for change in [None,'payload','sidecar','extra','failed','unarchived','warning']:
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);files={'piece.json':b'{}\n','native-compile.log':b'unmodified log\n'}
                if change=='warning':files['native-compile.log']=b'source.c: warning: regression\n'
                sums={name:sha(raw) for name,raw in files.items()}
                for name,raw in files.items():(root/name).write_bytes(raw)
                (root/'SHA256SUMS').write_text(''.join(digest+'  '+name+'\n' for name,digest in sorted(sums.items())))
                job={'status':'succeeded','target':'er701','kind':'integrated-kernel','archived':{'verified_by':'fixture'},'spec':spec(),'artifact_sums':sums}
                if change=='payload':(root/'piece.json').write_bytes(b'changed')
                elif change=='sidecar':(root/'SHA256SUMS').write_text('wrong')
                elif change=='extra':(root/'unexpected').write_text('unreviewed')
                elif change=='failed':job['status']='failed'
                elif change=='unarchived':job['archived']={}
                if change:
                    with self.subTest(change=change),self.assertRaises(ValueError):API['native'](job,root)
                else:self.assertEqual(API['native'](job,root),{'piece.json':sums['piece.json']})


if __name__=='__main__':unittest.main()
