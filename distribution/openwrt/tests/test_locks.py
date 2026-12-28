import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('locks', ROOT / 'distribution/openwrt/tools/check-locks.py')
locks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(locks)

class Pins(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ['distribution/openwrt/source-lock.json', 'distribution/openwrt/feeds-lock.json',
                     'distribution/openwrt/openwrt-25.12.6/openwrt-25.12.6.toml', 'build-platform/catalogue.json']:
            dest = self.root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, dest)
    def change(self, name, fn):
        path = self.root / name
        doc = json.loads(path.read_text()); fn(doc); path.write_text(json.dumps(doc))
    def test_current(self):
        self.assertEqual(locks.verify(self.root)['feeds'], 5)
    def test_changed_CAS_bytes(self):
        self.change('distribution/openwrt/source-lock.json', lambda d: d['artifacts']['sdk'].update(sha256='0'*64))
        with self.assertRaisesRegex(ValueError, 'CAS content drift'): locks.verify(self.root)
    def test_changed_source(self):
        self.change('distribution/openwrt/source-lock.json', lambda d: d.update(commit='0'*40))
        with self.assertRaises(ValueError): locks.verify(self.root)
    def test_duplicate_feed(self):
        self.change('distribution/openwrt/feeds-lock.json', lambda d: d['feeds'].append(d['feeds'][0]))
        with self.assertRaisesRegex(ValueError, 'duplicate'): locks.verify(self.root)
    def test_release_feed_inventory(self):
        feeds = json.loads((self.root/'distribution/openwrt/feeds-lock.json').read_text())['feeds']
        source = self.root/'source'; source.mkdir()
        text = '\n'.join('src-git '+f['name']+' '+f['url']+'^'+f['commit'] for f in feeds)
        (source/'feeds.conf.default').write_text(text)
        self.assertTrue(locks.verify(self.root, source)['source_feed_file_checked'])
        (source/'feeds.conf.default').write_text(text.splitlines()[0])
        with self.assertRaisesRegex(ValueError, 'inventory differs'): locks.verify(self.root, source)
    def test_unpinned_feed_refused(self):
        source = self.root/'source'; source.mkdir()
        (source/'feeds.conf.default').write_text('src-git packages https://example.invalid/feed.git')
        with self.assertRaisesRegex(ValueError, 'unlocked'): locks.verify(self.root, source)

if __name__ == '__main__': unittest.main()
