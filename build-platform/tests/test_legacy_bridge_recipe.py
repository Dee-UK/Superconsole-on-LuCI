"""Exercise bridge selection in the actual shared recipe without compiling."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

RECIPE = Path(__file__).resolve().parents[1] / 'recipes/legacy-nft-core-lifetime.sh'


class BridgeRecipe(unittest.TestCase):
    def run_recipe(self, selection):
        with tempfile.TemporaryDirectory(prefix='bridge-recipe-') as td:
            root = Path(td)
            (root / 'bin').mkdir()
            (root / 'artifacts').mkdir()
            fake = root / 'bin/python3'
            fake.write_text('#!' + sys.executable + '\n' + '''import json, sys
from pathlib import Path
p=Path(sys.argv[sys.argv.index('--out')+1]);p.mkdir(parents=True)
(p/'arguments.json').write_text(json.dumps(sys.argv[1:]))
''')
            fake.chmod(0o755)
            env = dict(os.environ, PATH=str(root / 'bin') + ':' + os.environ['PATH'],
                       SCBUILD_JOBS='2', SCBUILD_ARTIFACTS=str(root / 'artifacts'))
            env.pop('SC_LEGACY_NFT_BRIDGE', None)
            if selection is not None:
                env['SC_LEGACY_NFT_BRIDGE'] = selection
            script = RECIPE.read_text().replace('/work/', str(root / 'work') + '/')
            r = subprocess.run(['bash', '-c', script], env=env, capture_output=True, text=True)
            args = root / 'artifacts/arguments.json'
            return r.returncode, json.loads(args.read_text()) if args.exists() else None

    def test_default_and_explicit_zero_preserve_original_invocation(self):
        for value in (None, '0', ''):
            rc, args = self.run_recipe(value)
            self.assertEqual(rc, 0)
            self.assertNotIn('--bridge', args)
            self.assertEqual(args[args.index('--jobs') + 1], '2')

    def test_device_selection_forwards_only_the_existing_bridge_option(self):
        rc, args = self.run_recipe('1')
        self.assertEqual(rc, 0)
        self.assertEqual(args.count('--bridge'), 1)

    def test_invalid_selection_never_invokes_compiler(self):
        for value in ('2', 'yes', '--bridge'):
            rc, args = self.run_recipe(value)
            self.assertEqual(rc, 2)
            self.assertIsNone(args)


if __name__ == '__main__':
    unittest.main()
