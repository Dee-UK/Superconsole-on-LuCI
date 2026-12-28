"""Early /dev must exist before the native kernel creates /dev/root."""
import hashlib
import json
from pathlib import Path
import runpy
import stat
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1] / 'tools'
layout = runpy.run_path(str(BASE / 'prepare-root-initramfs.py'))['root_layout']
records = runpy.run_path(str(BASE / 'prepare-ubi-bootstrap.py'))['records']


class RootLayout(unittest.TestCase):
    def test_native_early_root_nodes(self):
        raw = layout()
        self.assertEqual(raw, layout())
        self.assertEqual(len(raw) % 512, 0)
        rows = {name: (f, data) for name, f, data in records(raw)}
        self.assertEqual(set(rows), {'dev', 'dev/console', 'root'})
        for name, mode in [('dev', stat.S_IFDIR | 0o755),
                           ('dev/console', stat.S_IFCHR | 0o600),
                           ('root', stat.S_IFDIR | 0o700)]:
            f, data = rows[name]
            self.assertEqual(f[1], mode)
            self.assertEqual(f[2:4], [0, 0])
            self.assertEqual(data, b'')
        self.assertEqual(rows['dev/console'][0][9:11], [5, 1])
        # This archive cannot override the kernel's normal root-mount path.
        self.assertNotIn('init', rows)

    def test_cli_receipt_and_preservation(self):
        with tempfile.TemporaryDirectory() as t:
            out, receipt = Path(t) / 'root.cpio', Path(t) / 'receipt.json'
            cmd = [sys.executable, '-I', str(BASE / 'prepare-root-initramfs.py'),
                   '--output', str(out), '--receipt', str(receipt)]
            subprocess.run(cmd, check=True, capture_output=True)
            r = json.loads(receipt.read_text())
            self.assertEqual(r['output-sha256'], hashlib.sha256(out.read_bytes()).hexdigest())
            self.assertTrue(r['kernel-native-root-handoff'])
            before = out.read_bytes(), receipt.read_bytes()
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertEqual((out.read_bytes(), receipt.read_bytes()), before)


if __name__ == '__main__':
    unittest.main()
