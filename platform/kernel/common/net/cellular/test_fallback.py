#!/usr/bin/env python3
"""Exact source admission and ownership-preserving RX transformation guards."""
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest

API=runpy.run_path(str(Path(__file__).with_name('prepare-software-fallback.py')))
BODY='''static int dpmaif_send_med_skb_to_net(void)
{
	int ppe_result = 0;
	/* Ignore a closing brace } in a comment. */
	const char *ignored = "}";
	if (ppe_result) { return 1; }
	return 0;
}'''
sha=lambda text:hashlib.sha256(text.encode()).hexdigest()


class Fallback(unittest.TestCase):
    def test_exact_function_extraction_and_only_default_changes(self):
        text='int unrelated;\n'+BODY+'\nint following;\n'
        self.assertEqual(API['function'](text),BODY)
        fixed=API['corrected'](BODY)
        self.assertIn('int ppe_result = 1;',fixed)
        self.assertEqual(fixed.replace('int ppe_result = 1; /* No hook retains software RX ownership. */','int ppe_result = 0;'),BODY)

    def test_missing_duplicate_and_changed_native_context_refused(self):
        for text in ['no routine',BODY+'\n'+BODY,BODY[:-1]]:
            with self.assertRaises(ValueError):API['function'](text)
        for text in [BODY.replace('= 0;','= 1;',1),BODY.replace('if (ppe_result) {','if (1) {')]:
            with self.assertRaises(ValueError):API['corrected'](text)

    def test_wrong_preimage_postimage_and_repeat_preserve_existing_state(self):
        before=BODY+'\n';after=API['corrected'](BODY)+'\n'
        lock={'version':1,'source-before-sha256':sha(before),'source-after-sha256':sha(after),
              'function-before-sha256':sha(BODY),'function-after-sha256':sha(API['corrected'](BODY))}
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'source.c';p.write_text(before)
            for field in ['source-before-sha256','function-before-sha256','function-after-sha256','source-after-sha256']:
                changed=dict(lock);changed[field]='0'*64
                with self.subTest(field=field),self.assertRaises(ValueError):API['prepare'](p,changed)
                self.assertEqual(p.read_text(),before)
            result=API['prepare'](p,lock)
            self.assertEqual(p.read_text(),after)
            self.assertFalse(result['legacy-HNAT-owner-added'])
            with self.assertRaises(ValueError):API['prepare'](p,lock)


if __name__=='__main__':unittest.main()
