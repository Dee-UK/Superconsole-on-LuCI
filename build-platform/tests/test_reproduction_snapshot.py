"""Archived worktree builds reproduce independently of current profile drift."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from scbuild import cli
from scbuild.core import ScbuildError


class ReproductionSnapshot(unittest.TestCase):
    def setUp(self):
        guard=patch.dict(os.environ,{},clear=False);guard.start();self.addCleanup(guard.stop)

    def test_archived_start_does_not_require_current_build_kind(self):
        ctx=SimpleNamespace(store=SimpleNamespace(load=lambda _: {'status':'succeeded'}))
        profile=Mock();profile.build.side_effect=ScbuildError('kind absent from current checkout')
        snap={'target':'board','kind':'new-kind','source':{'commit':'a'*40}}
        with patch.object(cli,'create_job',return_value={'id':'job'}) as create, \
             patch.object(cli,'run_job',return_value=0),patch.object(cli,'snapshot_spec') as snapshot:
            self.assertEqual(cli.start_build(ctx,profile,'new-kind',False,True,origin='old',snap=snap),0)
            create.assert_called_once_with(ctx,snap,origin='old')
            snapshot.assert_not_called();profile.build.assert_not_called()

    def test_fresh_build_still_resolves_and_validates_current_spec(self):
        ctx=SimpleNamespace(store=SimpleNamespace(load=lambda _: {'status':'succeeded'}))
        profile=Mock();snap={'target':'board','kind':'kind'}
        with patch.object(cli,'create_job',return_value={'id':'job'}), \
             patch.object(cli,'run_job',return_value=0),patch.object(cli,'snapshot_spec',return_value=snap) as snapshot:
            cli.start_build(ctx,profile,'kind',False,True)
            profile.build.assert_called_once_with('kind')
            snapshot.assert_called_once_with(ctx,profile,profile.build.return_value)

    def reproduce(self,mutation=None):
        manifest={'kind':'new-kind','spec':{'target':'board','kind':'new-kind','recipe_text':'original recipe',
                  'source':{'commit':'a'*40},'inputs':[{'id':'immutable','sha256':'b'*64}]},
                  'artifacts':{'Image':'c'*64}}
        if mutation:mutation(manifest)
        saved=copy.deepcopy(manifest)
        profile=Mock(id='board');profile.build.side_effect=ScbuildError('current profile has no such kind')
        with tempfile.TemporaryDirectory() as temporary:
            ctx=SimpleNamespace(profiles={},nas=Mock(),store=Mock(),cfg=SimpleNamespace(receipts_dir=Path(temporary)))
            ctx.nas.path.side_effect=lambda p:p
            ctx.nas.sh.return_value=SimpleNamespace(stdout=json.dumps(manifest).encode())
            ctx.store.all.return_value=[{'id':'repeat','origin':'old','status':'succeeded',
                                          'artifact_sums':manifest['artifacts'],'result':{}}]
            with patch.object(cli.core,'resolve_target',return_value=profile), \
                 patch.object(cli,'start_build',return_value=0) as start:
                args=SimpleNamespace(target='board',build_id='old',archive=True)
                if mutation:
                    with self.assertRaises(ScbuildError):cli.cmd_reproduce(ctx,args)
                    start.assert_not_called();self.assertEqual(list(Path(temporary).iterdir()),[])
                else:
                    self.assertEqual(cli.cmd_reproduce(ctx,args),0)
                    supplied=start.call_args.kwargs['snap']
                    self.assertEqual(supplied,{**saved['spec'],'no_archive':False})
                    self.assertEqual(start.call_args.kwargs['origin'],'old')
                    report=json.loads((Path(temporary)/'reproduce-repeat.json').read_text())
                    self.assertTrue(report['bit_identical'])
                profile.build.assert_not_called()

    def test_missing_current_kind_uses_only_archived_definitions(self):
        self.reproduce()

    def test_archive_target_or_kind_mismatch_refused_before_job(self):
        for name,value in [('target','other'),('kind','other')]:
            with self.subTest(name=name):self.reproduce(lambda m:m['spec'].__setitem__(name,value))


if __name__=='__main__':unittest.main()
