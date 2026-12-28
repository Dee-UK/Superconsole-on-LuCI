#!/usr/bin/env python3
"""Trial publication contract tests; real archive/reproduction gates run separately."""
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
PUB = runpy.run_path(str(BASE / 'tools/publish-ppe-trial.py'))
DERIVE = runpy.run_path(str(BASE / 'tools/derive-ppe-trial.py'))


class PPEPublication(unittest.TestCase):
    def test_only_verified_archive_default_is_normalized(self):
        original = {'source': {'commit': 'a' * 40}, 'inputs': [{'sha256': 'b' * 64}]}
        reproduced = {**original, 'no_archive': False}
        self.assertEqual(PUB['comparable_spec'](original), PUB['comparable_spec'](reproduced))
        self.assertNotEqual(PUB['comparable_spec'](original), PUB['comparable_spec']({**original, 'source': {'commit': 'c' * 40}}))
        with self.assertRaisesRegex(ValueError, 'retain verified archiving'):
            PUB['comparable_spec']({**original, 'no_archive': True})
        self.assertNotIn('no_archive', original)

    def test_regulatory_trust_allows_only_exact_config_rebinding(self):
        receipt = {'schema': 1, 'config-sha256': 'a' * 64,
                   'certificates': [{'source': 'reference.hex', 'sha256': 'b' * 64}]}
        old = {'artifacts': {'kernel.config': 'a' * 64,
               'regdb-certificates.json': hashlib.sha256(PUB['encoded'](receipt)).hexdigest()}}
        receipt['config-sha256'] = 'c' * 64
        PUB['check_regdb_rebinding'](receipt, old, 'c' * 64)
        with self.assertRaisesRegex(ValueError, 'another configuration'):
            PUB['check_regdb_rebinding'](receipt, old, 'd' * 64)
        receipt['certificates'][0]['sha256'] = 'e' * 64
        with self.assertRaisesRegex(ValueError, 'regulatory trust'):
            PUB['check_regdb_rebinding'](receipt, old, 'c' * 64)

    def test_independent_profile_retains_unit_consumption_contracts(self):
        old = json.loads((PUB['COMMON'] / 'features/profiles/e5-platform-alpha-2.json').read_text())
        new = PUB['profile_for']({'spec': {'source': {'commit': 'a' * 40}}})
        for name in ('hardware-identity', 'wireless-calibration', 'wireless-firmware'):
            self.assertEqual(new['board-contracts'][name], old['board-contracts'][name])
        self.assertEqual(new['features']['native-ppe']['selection'], 'selected')
        catalogue = json.loads((PUB['COMMON'] / 'features/catalogue.json').read_text())
        self.assertEqual(set(new['features']), set(catalogue['features']))
        self.assertEqual(old['features']['native-ppe']['selection'], 'not-selected')
        self.assertNotEqual(new['board-contracts']['alpha-freeze']['cohort-id'], old['board-contracts']['alpha-freeze']['cohort-id'])

    def test_source_attestation_tracks_final_pipeline_postimages(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            rows = {
                'path-abi-source.json': {'path': 'include/linux/netdevice.h', 'after': 'abi'},
                'native-path-source.json': {'files': {'ccmni.c': {'after': 'path-stage'}}},
                'resource-source.json': {'changes': [{'path': 'drivers/net/mediatek-ppe/Makefile', 'after': 'resource-stage'}]},
                'native-core-source.json': {'components': {'ipv4': {'include/linux/profile.h': 'profile'}, **{
                    name: {'owned': {name + '.c': name}} for name in ('rule', 'engine', 'frontend')}}},
                'sspm-source.json': {'files': {'sspm_reservedmem.c': {'after': 'checked-sspm'}}},
                'med-owner-source.json': {'files': {'ccmni.c': {'after': 'med-owner-stage'}}},
                'eth-host-source.json': {'outputs': {'drivers/net/mediatek-ppe/Makefile': 'host-stage'}},
            }
            for name, value in rows.items():
                (root / name).write_text(json.dumps(value))
            result = PUB['expected_sources'](root)
            self.assertEqual(result['ccmni.c'], 'med-owner-stage')
            self.assertEqual(result['drivers/net/mediatek-ppe/Makefile'], 'host-stage')
            self.assertEqual(result['drivers/misc/mediatek/sspm/v2/sspm_reservedmem.c'], 'checked-sspm')
            self.assertEqual(result['drivers/net/mediatek-ppe/engine.c'], 'engine')

    def test_readonly_derivation_rejects_unsafe_or_changed_source_before_elf(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / 'work/source/linux/source.c'
            source.parent.mkdir(parents=True)
            source.write_bytes(b'changed')
            for name in ('../outside', '/absolute'):
                with self.assertRaisesRegex(ValueError, 'unsafe source'):
                    DERIVE['derive'](root, {}, {name: 'a' * 64})
            with self.assertRaisesRegex(ValueError, 'postcompiler source differs'):
                DERIVE['derive'](root, {}, {'source.c': hashlib.sha256(b'original').hexdigest()})
            self.assertEqual(source.read_bytes(), b'changed')

    def test_readonly_derivation_refuses_symlink_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / 'work/source/linux'
            source.mkdir(parents=True)
            (root / 'other.c').write_bytes(b'original')
            (source / 'source.c').symlink_to(root / 'other.c')
            with self.assertRaisesRegex(ValueError, 'symlink'):
                DERIVE['derive'](root, {}, {'source.c': hashlib.sha256(b'original').hexdigest()})


if __name__ == '__main__':
    unittest.main()
