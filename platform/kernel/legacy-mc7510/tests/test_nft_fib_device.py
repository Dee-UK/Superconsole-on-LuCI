#!/usr/bin/env python3
"""Strict single-consumer migration with all preimages checked before writes."""
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]/'nft/packet'
PREPARE = runpy.run_path(str(BASE/'prepare-fib.py'))
EXECUTE = runpy.run_path(str(BASE/'execute-fib.py'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()


class FIBDevice(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.header = self.root/'include/net/netfilter/nft_fib.h'; self.header.parent.mkdir(parents=True)
        self.old_view = self.root/'net/netfilter/device_view54.h'; self.old_view.parent.mkdir(parents=True)
        self.new_view = self.header.parent/'device_view54.h'
        self.before = b'#include <net/netfilter/nf_tables.h>\nreturn skb->pkt_type == PACKET_LOOPBACK || in->flags & IFF_LOOPBACK;\n'
        self.header.write_bytes(self.before)
        self.view = (BASE.parent/'device_view54.h').read_bytes(); self.old_view.write_bytes(self.view)
        self.lock = {'source-before-sha256': sha(self.before),
                     'source-after-sha256': sha(PREPARE['transform'](self.before)),
                     'device-view-sha256': sha(self.view)}

    def test_only_real_flags_consumer_changes_and_repeat_refused(self):
        report = PREPARE['prepare'](self.root, self.lock)
        self.assertEqual(report['migrated-flags-reads'], 1)
        self.assertIn(b'sc_dev_flags(in) & IFF_LOOPBACK', self.header.read_bytes())
        self.assertIn(b'skb->pkt_type == PACKET_LOOPBACK', self.header.read_bytes())
        self.assertEqual(self.new_view.read_bytes(), self.view)
        self.assertEqual(self.old_view.read_bytes(), self.view)
        with self.assertRaises(ValueError): PREPARE['prepare'](self.root, self.lock)

    def test_preimage_mismatch_never_partially_changes_tree(self):
        for kind in ['source', 'view', 'postimage', 'canonical']:
            self.header.write_bytes(self.before); self.old_view.write_bytes(self.view)
            lock = dict(self.lock)
            if kind == 'source': self.header.write_bytes(self.before+b'changed\n')
            if kind == 'view': self.old_view.write_bytes(self.view+b'changed\n')
            if kind == 'postimage': lock['source-after-sha256'] = '0'*64
            if kind == 'canonical': lock['device-view-sha256'] = '0'*64
            before = self.header.read_bytes()
            with self.subTest(kind=kind), self.assertRaises(ValueError): PREPARE['prepare'](self.root, lock)
            self.assertEqual(self.header.read_bytes(), before)
            self.assertFalse(self.new_view.exists())

    def test_ambiguous_anchors_or_symlink_refused(self):
        for data in [self.before*2, self.before.replace(b'in->flags', b'in->gflags')]:
            with self.assertRaises(ValueError): PREPARE['transform'](data)
        self.new_view.symlink_to(self.old_view)
        with self.assertRaises(ValueError): PREPARE['prepare'](self.root, self.lock)
        self.assertEqual(self.header.read_bytes(), self.before)

    def test_exact_bounded_witness_markers(self):
        log = 'RETAINED_FIB_DEVICE_FLAGS_96_CASES_PASS\nFIB_DEVICE_ALL_PASS\n'; EXECUTE['validate_log'](log)
        for data in [log+log, log.replace('96_CASES', '95_CASES'), log+'FAIL\n', log+'EXCEPTION\n']:
            with self.assertRaises(ValueError): EXECUTE['validate_log'](data)


if __name__ == '__main__': unittest.main()
