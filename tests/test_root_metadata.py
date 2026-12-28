import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('root_metadata', ROOT / 'devices/mc7510/tools/reconcile-root-metadata.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Metadata(unittest.TestCase):
    def test_production_is_distinct_and_purpose_pinned(self):
        p = ROOT / 'devices/mc7510/boot-authority-production.json'
        self.assertEqual(len(m.authority(p, m.sha(p), 'production')['keys']), 2)
        with self.assertRaises(AssertionError):
            m.authority(p, m.sha(p), 'development')
        d = ROOT / 'devices/mc7510/boot-authority-development.json'
        with self.assertRaises(AssertionError):
            m.authority(d, m.sha(d), 'production')

    def test_pinned_public_authority(self):
        p = ROOT / 'devices/mc7510/boot-authority-development.json'
        self.assertEqual(len(m.authority(p, m.sha(p))['keys']), 2)
        with self.assertRaises(AssertionError):
            m.authority(p, '0' * 64)

    def test_wrong_key_and_extra_material_refused(self):
        x = json.loads((ROOT / 'devices/mc7510/boot-authority-development.json').read_text())
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'authority.json'
            x['keys'][0]['id'] = '0' * 64
            p.write_text(json.dumps(x))
            with self.assertRaises(AssertionError):
                m.authority(p, m.sha(p))
            x['keys'][0]['id'] = hashlib.sha256(__import__('base64').b64decode(x['keys'][0]['public_key'][8:])).hexdigest()
            x['extra'] = 'not an authority field'
            p.write_text(json.dumps(x))
            with self.assertRaises(AssertionError):
                m.authority(p, m.sha(p))

    def test_inventory_tracks_data_modes_and_links(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / 'file').write_bytes(b'accepted')
            (p / 'link').symlink_to('file')
            before = m.inventory(p)
            (p / 'file').write_bytes(b'changed')
            self.assertNotEqual(before['file'], m.inventory(p)['file'])
            (p / 'file').write_bytes(b'accepted')
            (p / 'file').chmod(0o600)
            self.assertNotEqual(before['file'], m.inventory(p)['file'])
            (p / 'link').unlink()
            (p / 'link').symlink_to('other')
            self.assertNotEqual(before['link'], m.inventory(p)['link'])


if __name__ == '__main__':
    unittest.main()
