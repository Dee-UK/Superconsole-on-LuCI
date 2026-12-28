"""Failure-path checks for the source composition trust boundary."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

RECIPE = Path(__file__).resolve().parents[1] / 'recipe/prepare-k1.py'
spec = importlib.util.spec_from_file_location('prepare_k1', RECIPE)
k1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(k1)


def sha(data):
    return hashlib.sha256(data).hexdigest()


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.reference = self.root / 'openwrt'
        self.generic = self.reference / 'target/linux/generic'
        files = {'scripts/patch-kernel.sh': b'helper',
                 'target/linux/generic/files/header.h': b'header',
                 'target/linux/generic/backport-6.12/001.patch': b'patch'}
        for name, data in files.items():
            p = self.reference / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        self.inventory = self.root / 'inventory.json'
        self.inventory.write_text(json.dumps({'archive_sha256': 'a' * 64,
            'absent_overlays': ['files-6.12'],
            'files': {n: sha(d) for n, d in files.items()}}))
        self.ow = {'tree_sha256': 'a' * 64, 'inventory_sha256': k1.digest(self.inventory),
                   'overlays': ['files', 'files-6.12'], 'patch_groups': ['backport-6.12']}
        context = patch.object(k1, 'INVENTORY', self.inventory)
        context.start()
        self.addCleanup(context.stop)

    def test_expected_absence_is_accepted(self):
        k1.verify_generic(self.reference, self.ow)

    def test_missing_patch_directory_is_rejected(self):
        (self.generic / 'backport-6.12/001.patch').unlink()
        (self.generic / 'backport-6.12').rmdir()
        with self.assertRaisesRegex(ValueError, 'missing generic'):
            k1.verify_generic(self.reference, self.ow)

    def test_unpinned_patch_is_rejected(self):
        (self.generic / 'backport-6.12/002.patch').write_text('extra')
        with self.assertRaisesRegex(ValueError, 'pinned file inventory'):
            k1.verify_generic(self.reference, self.ow)

    def test_changed_patch_is_rejected(self):
        (self.generic / 'backport-6.12/001.patch').write_text('changed')
        with self.assertRaisesRegex(ValueError, 'pinned file inventory'):
            k1.verify_generic(self.reference, self.ow)

    def test_unexpected_overlay_is_rejected(self):
        (self.generic / 'files-6.12').mkdir()
        with self.assertRaisesRegex(ValueError, 'unexpected overlay'):
            k1.verify_generic(self.reference, self.ow)

    def test_symlink_is_rejected(self):
        p = self.generic / 'files/header.h'
        p.unlink()
        p.symlink_to(self.inventory)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            k1.verify_generic(self.reference, self.ow)

    def test_changed_inventory_is_rejected(self):
        self.inventory.write_text('{}')
        with self.assertRaisesRegex(ValueError, 'inventory digest'):
            k1.verify_generic(self.reference, self.ow)

    def test_wrong_archive_identity_is_rejected(self):
        self.ow['tree_sha256'] = 'b' * 64
        with self.assertRaisesRegex(ValueError, 'another OpenWrt archive'):
            k1.verify_generic(self.reference, self.ow)

    def test_late_bad_donor_does_not_modify_destination(self):
        donor = self.root / 'donor'
        destination = self.root / 'output'
        donor.mkdir()
        destination.mkdir()
        rows = []
        for name in ['first.c', 'last.c']:
            before = b'static int remove(struct platform_device *pdev)\n{\n\treturn 0;\n}\n'
            after = b'static void remove(struct platform_device *pdev)\n{\n}\n'
            (donor / name).write_bytes(before)
            rows.append({'path': name, 'callback': 'remove', 'donor_sha256': sha(before),
                         'adapted_sha256': sha(after)})
        (destination / 'first.c').write_text('preserved')
        (donor / 'last.c').write_text('wrong source')
        with self.assertRaisesRegex(ValueError, 'unexpected donor digest'):
            k1.prepare_memory(donor, destination, rows)
        self.assertEqual((destination / 'first.c').read_text(), 'preserved')
        self.assertFalse((destination / 'last.c').exists())


if __name__ == '__main__':
    unittest.main()
