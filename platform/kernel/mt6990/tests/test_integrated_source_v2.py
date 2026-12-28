#!/usr/bin/env python3
"""Composition rules of prepare-integrated-source-v2.py with the v1 verification and the
stage plans replaced by stubs (the real inputs are private kernel trees)."""
import hashlib
import runpy
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sha = lambda b: hashlib.sha256(b).hexdigest()


def load():
    return runpy.run_path(str(ROOT / 'recipe/prepare-integrated-source-v2.py'))


def tree(tmp):
    t = Path(tmp) / 'linux'
    for n, body in {'drivers/misc/mediatek/medmcu/rv33/medmcu_helper.c': b'med old',
                    'drivers/net/mediatek-ppe/mtk_ppe_native_ft.c': b'ft old',
                    'Makefile': b'top'}.items():
        (t / n).parent.mkdir(parents=True, exist_ok=True)
        (t / n).write_bytes(body)
    return t


def stub(g, med=b'med new', ft=b'ft new', side_effect=None, v1_error=None):
    def verify(entries, lock):
        if v1_error:
            raise ValueError(v1_error)
        return {'source-inventory-sha256': 'v1', 'source-entries': len(entries),
                'all-composition-layers-reversed-exactly': True}

    def plan_med(t, ppe, git):
        if side_effect:
            side_effect(t)
        p = t / 'drivers/misc/mediatek/medmcu/rv33/medmcu_helper.c'
        return {p: med}, {'file': 'med'}

    def plan_ppe(t, ppe, git, med_after=None):
        assert med_after == med
        return {t / 'drivers/net/mediatek-ppe/mtk_ppe_native_ft.c': ft}, {'copied': {}}

    g['VERIFY_V1']['verify'] = verify
    g['REFRESH'].update(plan_med=plan_med, plan_ppe=plan_ppe)


class ComposeV2(unittest.TestCase):
    def test_declared_stages_are_applied_and_recorded(self):
        g = load(); stub(g)
        with tempfile.TemporaryDirectory() as tmp:
            t = tree(tmp)
            r = g['compose'](t, Path(tmp), {})
            self.assertEqual((t / 'drivers/net/mediatek-ppe/mtk_ppe_native_ft.c').read_bytes(), b'ft new')
            self.assertEqual(set(r['files']), {'drivers/misc/mediatek/medmcu/rv33/medmcu_helper.c',
                                               'drivers/net/mediatek-ppe/mtk_ppe_native_ft.c'})
            self.assertEqual(r['files']['drivers/net/mediatek-ppe/mtk_ppe_native_ft.c']['after'], sha(b'ft new'))
            self.assertEqual(r['source-entries'], 3)
            self.assertEqual(r['source-id'], 'mt6990-integrated-source-v2')
            self.assertFalse(r['hardware-qualified'])

    def test_change_outside_the_stages_is_refused(self):
        g = load(); stub(g, side_effect=lambda t: (t / 'Makefile').write_bytes(b'tampered'))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit) as e:
                g['compose'](tree(tmp), Path(tmp), {})
            self.assertIn('outside the declared stages', str(e.exception))

    def test_unadmitted_input_writes_nothing(self):
        g = load(); stub(g, v1_error='complete integrated source differs')
        with tempfile.TemporaryDirectory() as tmp:
            t = tree(tmp)
            with self.assertRaises(ValueError):
                g['compose'](t, Path(tmp), {})
            self.assertEqual((t / 'drivers/net/mediatek-ppe/mtk_ppe_native_ft.c').read_bytes(), b'ft old')


if __name__ == '__main__':
    unittest.main()
