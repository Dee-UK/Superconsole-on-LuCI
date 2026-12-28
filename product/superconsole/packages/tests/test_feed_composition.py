"""Actual source composition with unrelated layers deliberately absent."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
COMPOSER = ROOT / 'product/superconsole/packages/compose-feed.sh'

class FeedComposition(unittest.TestCase):
    def test_ui_and_core_need_no_modem_kernel_os_or_theme_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            product = Path(tmp) / 'product'
            # Only the selected application sources and native package metadata exist.
            for rel in ['product/superconsole/packages/feed', 'product/superconsole/core',
                        'product/superconsole/ui']:
                shutil.copytree(ROOT / rel, product / rel)
            feed = Path(tmp) / 'feed'
            subprocess.run(['bash', '-eu', '-c',
                'P=$1; source "$2"; compose_product_feed "$3" /missing-license "$4"',
                'bash', str(product), str(COMPOSER), str(feed),
                'superconsole-core luci-app-superconsole'], check=True)
            self.assertEqual((feed / 'superconsole-core/src/rpc/superconsole.uc').read_bytes(),
                             (ROOT / 'product/superconsole/core/rpc/superconsole.uc').read_bytes())
            self.assertTrue((feed / 'luci-app-superconsole/htdocs').is_dir())
            for rel in ['superconsole-radiod/src', 'superconsole-t750-backend/src',
                        'luci-theme-superconsole/htdocs', 'luci-app-superconsole-system/src']:
                self.assertFalse((feed / rel).exists(), rel)

    def test_newline_separated_selection_stages_the_selected_sources(self):
        # compose-distribution.sh passes the packages OpenWrt selected, one per line.
        with tempfile.TemporaryDirectory() as tmp:
            product = Path(tmp) / 'product'
            for rel in ['product/superconsole/packages/feed', 'product/superconsole/core',
                        'product/superconsole/ui', 'product/superconsole/system-ui',
                        'product/superconsole/radio/engine']:
                shutil.copytree(ROOT / rel, product / rel)
            feed = Path(tmp) / 'feed'
            subprocess.run(['bash', '-eu', '-c',
                'P=$1; source "$2"; compose_product_feed "$3" /missing-license "$4"',
                'bash', str(product), str(COMPOSER), str(feed),
                'busybox\nsuperconsole-core\nsuperconsole-radiod\nluci-app-superconsole\nluci-app-superconsole-system\n'], check=True)
            self.assertTrue((feed / 'superconsole-core/src/rpc/superconsole.uc').is_file())
            self.assertTrue((feed / 'superconsole-radiod/src/go.mod').is_file())
            system = feed / 'luci-app-superconsole-system'
            self.assertTrue((system / 'src/diagnostic-run.c').is_file())
            self.assertTrue((system / 'root/usr/share/ucode/luci/template/admin_status/superconsole-overview.ut').is_file())
            self.assertFalse((feed / 'superconsole-t750-backend/src').exists())

    def test_platform_only_composes_no_application_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); product = root / 'product'
            shutil.copytree(ROOT / 'product/superconsole/packages/feed',
                            product / 'product/superconsole/packages/feed')
            subprocess.run(['bash', '-eu', '-c',
                'P=$1; source "$2"; compose_product_feed "$3" /missing-license ""',
                'bash', str(product), str(COMPOSER), str(root / 'feed')], check=True)
            self.assertFalse(any((root / 'feed').glob('*/src')))

if __name__ == '__main__':
    unittest.main()
