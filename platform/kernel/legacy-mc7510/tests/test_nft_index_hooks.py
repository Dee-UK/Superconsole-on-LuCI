#!/usr/bin/env python3
"""Compiler DWARF is reference evidence; instruction/log guards fail closed."""
from pathlib import Path
import runpy
import unittest

BASE = Path(__file__).resolve().parents[1]
DWARF = runpy.run_path(str(BASE/'tools/inspect-header-dwarf.py'))
FIXTURE = runpy.run_path(str(BASE/'nft/packet/check-index-hooks.py'))
DROP = runpy.run_path(str(BASE/'nft/packet/check-packet-drop.py'))


def structure(offset=1, size=48, member_offset=8):
    return f''' <1><{offset:x}>: Abbrev Number: 1 (DW_TAG_structure_type)
    <1>   DW_AT_name        : (strp) (offset: 0x1): sample
    <2>   DW_AT_byte_size   : (data1) {size}
 <2><{offset+1:x}>: Abbrev Number: 2 (DW_TAG_member)
    <3>   DW_AT_name        : (string) member
    <4>   DW_AT_data_member_location: (data1) {member_offset}
 <2><{offset+2:x}>: Abbrev Number: 0
'''


class IndexHooks(unittest.TestCase):
    def test_direct_constant_members_only(self):
        parsed = DWARF['parse'](structure(), ['sample', 'missing'])
        self.assertEqual(parsed['sample'], {'byte-size': 48, 'direct-members': {'member': 8},
                                           'unresolved-or-bit-members': []})
        self.assertEqual(parsed['missing'], {'status': 'not-observed-in-this-reference'})

    def test_expression_and_bit_members_are_unresolved(self):
        for value in ['(exprloc) 2 byte block: 23 8 (DW_OP_plus_uconst: 8)', '(sdata) -1']:
            text = structure().replace('(data1) 8', value)
            self.assertEqual(DWARF['parse'](text, ['sample'])['sample']['direct-members'], {})
        text = structure().replace(' <2><3>', '    <5>   DW_AT_bit_size: (data1) 1\n <2><3>')
        self.assertEqual(DWARF['parse'](text, ['sample'])['sample']['unresolved-or-bit-members'], ['member'])

    def test_nested_anonymous_members_not_flattened(self):
        text = structure().replace(' <2><3>', ''' <3><4>: Abbrev Number: 2 (DW_TAG_member)
    <5>   DW_AT_name: (string) nested
    <6>   DW_AT_data_member_location: (data1) 4
 <2><3>''')
        self.assertEqual(DWARF['parse'](text, ['sample'])['sample']['direct-members'], {'member': 8})

    def test_duplicate_conflicting_and_out_of_bounds_refused(self):
        bad = [structure()+structure(), structure()+structure(10, 49), structure(member_offset=48),
               structure().replace(' <2><3>', '    <5>   DW_AT_name: (string) duplicate\n <2><3>')]
        for text in bad:
            with self.subTest(text=text), self.assertRaises(ValueError): DWARF['parse'](text, ['sample'])
        with self.assertRaises(ValueError): DWARF['parse'](structure(), ['sample', 'sample'])
        with self.assertRaises(ValueError): DWARF['parse'](structure(), [])

    def test_identical_type_definitions_and_incomplete_declarations(self):
        self.assertEqual(DWARF['parse'](structure()+structure(10), ['sample']),
                         DWARF['parse'](structure(), ['sample']))
        declaration = ' <1><20>: Abbrev Number: 1 (DW_TAG_structure_type)\n    <21> DW_AT_name: (string) sample\n'
        self.assertEqual(DWARF['parse'](declaration, ['sample'])['sample'],
                         {'status': 'not-observed-in-this-reference'})

    def test_ifindex_witness_load_shape_width_offset(self):
        self.assertEqual(FIXTURE['load32'](0xb9410820),
                         {'destination-register': 0, 'base-register': 1, 'byte-offset': 264, 'width-bits': 32})
        for instruction in [0xf9408420, 0x39442020, 0xb9010820, 0x52800000]:
            with self.assertRaises(ValueError): FIXTURE['load32'](instruction)
        self.assertEqual(FIXTURE['load32'](0xb9410c20)['byte-offset'], 268)

    def test_exact_markers_and_faults(self):
        log = '\n'.join(FIXTURE['MARKERS'])+'\n'; FIXTURE['validate_log'](log)
        for marker in FIXTURE['MARKERS']:
            for changed in [log+marker, log.replace(marker, '')]:
                with self.assertRaises(ValueError): FIXTURE['validate_log'](changed)
        for fault in ['FAIL', 'EXCEPTION', 'UNEXPECTED']:
            with self.assertRaises(ValueError): FIXTURE['validate_log'](log+fault)

    def test_relative_branch_sign_and_opcode(self):
        self.assertEqual(DROP['branch_target'](0x97fffdf1, 0x6927fc), 0x691fc0)
        self.assertEqual(DROP['branch_target'](0x94000004, 0x1000), 0x1010)
        for instruction in [0x14000004, 0xd63f0000, 0x54000000]:
            with self.assertRaises(ValueError): DROP['branch_target'](instruction, 0x1000)

    def test_compiler_state_is_exact_without_target_equivalence(self):
        import copy
        header = {'whole-target-layout-qualified': False, 'types': {'nf_hook_state': {
            'byte-size': 48, 'direct-members': {'hook': 0, 'pf': 4, 'in': 8, 'out': 16,
                                             'sk': 24, 'net': 32, 'okfn': 40},
            'unresolved-or-bit-members': []}}}
        DROP['header_state'](header)
        changed = copy.deepcopy(header); changed['types']['nf_hook_state']['direct-members']['net'] = 24
        for invalid in [changed, {**header, 'whole-target-layout-qualified': True}]:
            with self.assertRaises(ValueError): DROP['header_state'](invalid)

    def test_drop_markers_must_be_complete_lines(self):
        log = '\n'.join(DROP['MARKERS'])+'\n'; DROP['validate_log'](log)
        for marker in DROP['MARKERS']:
            for changed in [log+marker, log.replace(marker, ''), log.replace(marker, 'prefix '+marker)]:
                with self.assertRaises(ValueError): DROP['validate_log'](changed)
        for fault in ['FAIL', 'EXCEPTION', 'UNEXPECTED']:
            with self.assertRaises(ValueError): DROP['validate_log'](log+fault)


if __name__ == '__main__': unittest.main()
