#!/usr/bin/env python3
"""Bounded original initramfs and narrowly reviewed source alignment guards."""
import hashlib
from pathlib import Path
import runpy
import stat
import struct
import unittest
from unittest.mock import patch

API = runpy.run_path(str(Path(__file__).resolve().parents[1]/'nft/packet/software-guest.py'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def cpio(items):
    output = bytearray()
    for name, mode, body, links in [*items, ('TRAILER!!!', 0, b'', 1)]:
        filename = name.encode()+b'\0'
        fields = [1, mode, 0, 0, links, 0, len(body), 0, 0, 0, 0, len(filename), 0]
        output.extend(b'070701'+''.join(f'{n:08x}' for n in fields).encode()+filename)
        output.extend(bytes((-len(output)) % 4)); output.extend(body)
        output.extend(bytes((-len(output)) % 4))
    return bytes(output)


class SoftwareGuest(unittest.TestCase):
    def test_namespace_view_must_match_before_module_staging(self):
        def module(offset,change=False):
            return struct.pack('<5I',0x90000001,0xb9400021,0xf9400000|((offset//8)<<10),
                               0xf8615800,0 if change else 0xd65f03c0)
        with patch.dict(API['MODULE']['CORE']['ELF'],{'sections':lambda raw:{'.text':raw}}), \
             patch.dict(API['MODULE']['CORE']['EXPORTS'],{'exports':lambda _: {'sc_nft_pernet':{'section':'.text','section-offset':0}}}):
            for offset in [0,3072,3088]:self.assertEqual(API['namespace_offset'](module(offset)),offset)
            self.assertEqual(API['namespace_compatible'](module(3088),module(3088)),{'original':3088,'candidate':3088})
            with self.assertRaisesRegex(ValueError,'namespace view differs'):
                API['namespace_compatible'](module(3088),module(3072))
            for raw in [module(3072)[:-1],module(3072,True),bytes(20)]:
                with self.assertRaises(ValueError):API['namespace_offset'](raw)

    def test_complete_regular_files_and_directory(self):
        raw = cpio([('lib', stat.S_IFDIR | 0o700, b'', 1), ('init', stat.S_IFREG | 0o500, b'code', 1)])
        result = API['cpio'](raw)
        self.assertEqual(result['init']['sha256'], sha(b'code'))
        self.assertEqual(result['lib']['type'], 'directory')

    def test_traversal_links_devices_duplicates_refused(self):
        for name, mode, links in [('../init', stat.S_IFREG, 1), ('/init', stat.S_IFREG, 1),
                                  ('./init', stat.S_IFREG, 1), ('.', stat.S_IFDIR, 1),
                                  ('init', stat.S_IFLNK, 1), ('init', stat.S_IFCHR, 1),
                                  ('init', stat.S_IFREG, 2)]:
            with self.subTest(name=name, mode=mode), self.assertRaises(ValueError):
                API['cpio'](cpio([(name, mode, b'', links)]))
        with self.assertRaises(ValueError): API['cpio'](cpio([('init', stat.S_IFREG, b'', 1)]*2))

    def test_truncated_or_trailing_payload_refused(self):
        raw = cpio([('init', stat.S_IFREG, b'code', 1)])
        for changed in [raw[:-1], raw+b'nonzero', b'bad'+raw[3:], raw[:109]]:
            with self.assertRaises(ValueError): API['cpio'](changed)
        with self.assertRaises(ValueError): API['cpio'](cpio([('d', stat.S_IFDIR, b'payload', 1)]))

    def test_source_alignment_never_ignores_runtime_changes(self):
        raw = API['COMMENT_CURRENT']+b'\nint runtime(void) { return 1; }\n'
        old = raw.replace(API['COMMENT_CURRENT'], API['COMMENT_HISTORICAL'])
        pin = {'alignment': 'api-comment-only', 'current-after': sha(raw), 'historical-after': sha(old)}
        API['align_source'](raw, pin)
        changed = raw.replace(b'return 1', b'return 0')
        for wanted in [pin, {**pin, 'current-after': sha(changed)}]:
            with self.assertRaises(ValueError): API['align_source'](changed, wanted)
        make = b'obj-m += existing.o\n'
        API['align_source'](make, {'alignment': 'external-bridge-build-entry', 'current-after': sha(make),
                                  'historical-after': sha(make+API['BRIDGE_ENTRY'])})
        with self.assertRaises(ValueError): API['align_source'](raw, {**pin, 'alignment': 'strip-arbitrary-code'})

    def test_replacement_changes_only_one_existing_regular_payload(self):
        raw=cpio([('lib',stat.S_IFDIR|0o700,b'',1),('init',stat.S_IFREG|0o500,b'program',1),
                  ('lib/core',stat.S_IFREG|0o400,b'old',1)])
        original=API['cpio'](raw)
        for payload in [b'',b'x',b'x'*129]:
            result,before=API['replace_member'](raw,'lib/core',payload)
            self.assertEqual(before,b'old');entries=API['cpio'](result)
            self.assertEqual(entries['init'],original['init']);self.assertEqual(entries['lib'],original['lib'])
            self.assertEqual(entries['lib/core']['mode'],original['lib/core']['mode'])
            self.assertEqual(entries['lib/core']['sha256'],sha(payload));self.assertEqual(API['cpio'](raw),original)
        for name in ['missing','lib','../init']:
            with self.assertRaises(ValueError):API['replace_member'](raw,name,b'new')
        with self.assertRaises(ValueError):API['replace_member'](raw[:-1],'init',b'new')

    def test_fault_counts_and_markers_are_exact(self):
        lock = {'pass-markers': ['A_PASS', 'B_PASS'], 'fault-counts': ['failures=71 optional_successes=0 finalize_allocations=0']}
        log = 'A_PASS\nB_PASS\nNS54_CONCAT_INTERVAL_KERNEL_ACCEPTED\nPIPAPO_FAULT_COUNTS '+lock['fault-counts'][0]+'\n'
        API['validate_log'](log, lock)
        for changed in [log+'A_PASS\n', log.replace('B_PASS', ''), log+'WARNING:\n', log.replace('failures=71', 'failures=70'), log.replace('finalize_allocations=0', 'finalize_allocations=1')]:
            with self.assertRaises(ValueError): API['validate_log'](changed, lock)


if __name__ == '__main__': unittest.main()
