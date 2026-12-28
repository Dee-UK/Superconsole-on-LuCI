#!/usr/bin/env python3
"""Public real lifecycle body/ownership regressions, without private inputs."""
from pathlib import Path
import runpy
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]/'nft'
API = runpy.run_path(str(BASE/'check-set-lifecycle.py'))


class Lifecycle(unittest.TestCase):
    def test_exact_template_ownership_and_unsafe_controls(self):
        result = API['exercise']((BASE/'set-lifecycle.inc').read_text())
        self.assertEqual(result['actual-routine-cases'], 4096)
        self.assertEqual(result['unsafe-lifecycle-mutations-rejected'], 6)
        self.assertFalse(result['Linux-RCU-qualified'])

    def test_wrong_generated_source_refused_before_compilation(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'source.c'; p.write_text('unrelated source')
            with self.assertRaises(ValueError): API['check'](p)

    def test_function_boundaries(self):
        text = (BASE/'set-lifecycle.inc').read_text()
        for name in API['NAMES']:
            a, b = API['body'](text, name)
            self.assertTrue(text[a:b].endswith('}'))
            with self.assertRaises(ValueError): API['body'](text+text[a:b], name)
        with self.assertRaises(ValueError): API['body']('static void broken(void) {', 'broken')


if __name__ == '__main__': unittest.main()
