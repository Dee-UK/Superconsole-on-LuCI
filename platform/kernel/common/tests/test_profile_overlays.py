#!/usr/bin/env python3
"""Validate actual checked-in overlays before admitting expensive compiler jobs."""
import copy
import hashlib
import json
from pathlib import Path
import runpy
import unittest

root = Path(__file__).resolve().parents[1]
api = runpy.run_path(str(root / 'tools/feature-manifest.py'))

class RealProfileOverlays(unittest.TestCase):
    def test_every_overlay_resolves_its_exact_base_and_preserves_contracts(self):
        folder = root / 'features/profiles'
        bases = {hashlib.sha256(p.read_bytes()).hexdigest(): p for p in folder.glob('*.json')
                 if not p.name.endswith('.overlay.json')}
        overlays = sorted(folder.glob('*.overlay.json'))
        self.assertTrue(overlays)
        for path in overlays:
            with self.subTest(overlay=path.name):
                overlay = json.loads(path.read_text())
                self.assertIn(overlay['base-profile-sha256'], bases)
                base = json.loads(bases[overlay['base-profile-sha256']].read_text())
                before = copy.deepcopy(base)
                result = api['overlay_profile'](base, overlay)
                self.assertEqual(base, before)
                self.assertEqual(result['device'], base['device'])
                self.assertEqual(result['soc'], base['soc'])
                self.assertEqual(set(result['features']), set(base['features']))
                for name, contract in base.get('board-contracts', {}).items():
                    if name != 'ethernet-switching':
                        self.assertEqual(result['board-contracts'][name], contract)

    def test_unknown_metadata_does_not_expand_the_runtime_contract(self):
        base = {'device': 'fixture', 'soc': 'soc', 'features': {}, 'board-contracts': {}}
        with self.assertRaisesRegex(ValueError, 'unknown board contract'):
            api['overlay_profile'](base, {'schema': 1, 'board-contracts': {'diagnostic-metadata': {'version': 1}}})

if __name__ == '__main__':
    unittest.main()
