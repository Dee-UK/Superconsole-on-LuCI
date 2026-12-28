import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest

API = runpy.run_path(str(Path(__file__).with_name('prepare-calibration.py')))
sha = API['sha']


class CalibrationPreparation(unittest.TestCase):
    def fixture(self, root):
        source = root / 'source'
        source.mkdir()
        (source / 'driver.c').write_bytes(b'old\n')
        (source / 'untouched.c').write_bytes(b'preserved\n')
        before = API['API']['inventory'](source)
        after = {name: row.copy() for name, row in before.items()}
        after['driver.c']['sha256'] = sha(b'new\n')
        after['include/owned.h'] = {'sha256': sha(b'owned\n'), 'executable': False}
        operations = {'operations': [{'path': 'driver.c', 'before': 'old', 'after': 'new'}]}
        pins = {'driver.c': {'before': sha(b'old\n'), 'after': sha(b'new\n')},
                'include/owned.h': {'after': sha(b'owned\n')}}
        lock = {'files': pins, 'operations-sha256': sha((json.dumps(operations, indent=2) + '\n').encode()),
                'input-inventory-sha256': API['API']['SOURCE']['identity'](before),
                'output-inventory-sha256': API['API']['SOURCE']['identity'](after)}
        return source, root / 'candidate', lock, operations, {'include/owned.h': b'owned\n'}

    def test_complete_preparation_preserves_inputs_and_unrelated_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, tree, lock, ops, headers = self.fixture(Path(tmp).resolve())
            result = API['prepare'](source, tree, lock, ops, headers)
            self.assertEqual((source / 'driver.c').read_bytes(), b'old\n')
            self.assertEqual((tree / 'driver.c').read_bytes(), b'new\n')
            self.assertEqual((tree / 'untouched.c').read_bytes(), b'preserved\n')
            self.assertFalse(result['native-compiler-qualified'])
            self.assertFalse(result['firmware-assembly-admitted'])
            with self.assertRaisesRegex(ValueError, 'fresh calibrated'):
                API['prepare'](source, tree, lock, ops, headers)

    def test_changed_input_operations_or_header_refused_before_writes(self):
        for mutation in ('input', 'operations', 'header'):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as tmp:
                source, tree, lock, ops, headers = self.fixture(Path(tmp).resolve())
                if mutation == 'input':
                    (source / 'untouched.c').write_bytes(b'changed')
                elif mutation == 'operations':
                    ops['operations'][0]['after'] = 'changed'
                else:
                    headers['include/owned.h'] = b'changed'
                with self.assertRaises(ValueError):
                    API['prepare'](source, tree, lock, ops, headers)
                self.assertFalse(tree.exists())

    def test_ambiguous_hook_cannot_silently_change_multiple_sites(self):
        source = {'driver.c': b'old old\n'}
        pins = {'driver.c': {'before': sha(source['driver.c']), 'after': sha(b'new new\n')}}
        with self.assertRaisesRegex(ValueError, 'not unique'):
            API['transform'](source, {}, [{'path': 'driver.c', 'before': 'old', 'after': 'new'}], pins)

    def test_explicit_unique_callback_scope_preserves_other_callback(self):
        source = {'driver.c': b'get: old\ndump: old\n'}
        pins = {'driver.c': {'before': sha(source['driver.c']), 'after': sha(b'get: old\ndump: new\n')}}
        operation = {'path': 'driver.c', 'scope-after': 'dump:', 'before': 'old', 'after': 'new'}
        result = API['transform'](source, {}, [operation], pins)
        self.assertEqual(result['driver.c'], b'get: old\ndump: new\n')
        operation['scope-after'] = 'missing:'
        with self.assertRaisesRegex(ValueError, 'scope is not unique'):
            API['transform'](source, {}, [operation], pins)


if __name__ == '__main__':
    unittest.main()
