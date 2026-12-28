#!/usr/bin/env python3
"""Compiler enums are explicit reference facts, not inferred vendor semantics."""
from pathlib import Path
import runpy
import unittest

API=runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/inspect-header-dwarf.py'))


def enum(offset=1,value='(data1) 1'):
    return f''' <1><{offset:x}>: Abbrev Number: 1 (DW_TAG_enumeration_type)
    <1> DW_AT_name: (string) sample
    <2> DW_AT_byte_size: (data1) 4
 <2><{offset+1:x}>: Abbrev Number: 2 (DW_TAG_enumerator)
    <3> DW_AT_name: (string) ITEM
    <4> DW_AT_const_value: {value}
 <2><{offset+2:x}>: Abbrev Number: 0
'''


class Enums(unittest.TestCase):
    def test_direct_constants_and_missing_are_distinct(self):
        r=API['parse_enums'](enum(),['sample','missing'])
        self.assertEqual(r['sample'],{'byte-size':4,'enumerators':{'ITEM':1},'unresolved-enumerators':[]})
        self.assertEqual(r['missing'],{'status':'not-observed-in-this-reference'})
        self.assertEqual(API['parse'](enum(),['sample'])['sample'],r['missing'])

    def test_signed_expressions_and_missing_values_not_guessed(self):
        for value in ['(sdata) -1','(exprloc) 1 byte block: 31','(data1) 0x1','']:
            r=API['parse_enums'](enum(value=value),['sample'])['sample']
            self.assertEqual(r['enumerators'],{});self.assertEqual(r['unresolved-enumerators'],['ITEM'])

    def test_incomplete_enum_is_not_a_definition(self):
        source=enum().replace('    <2> DW_AT_byte_size: (data1) 4\n','')
        self.assertEqual(API['parse_enums'](source,['sample'])['sample'],{'status':'not-observed-in-this-reference'})

    def test_repeated_equal_definitions_and_alias_values(self):
        self.assertEqual(API['parse_enums'](enum()+enum(10),['sample']),API['parse_enums'](enum(),['sample']))
        source=enum().replace(' <2><3>', ''' <2><4>: Abbrev Number: 2 (DW_TAG_enumerator)
    <5> DW_AT_name: (string) ALIAS
    <6> DW_AT_const_value: (data1) 1
 <2><3>''')
        self.assertEqual(API['parse_enums'](source,['sample'])['sample']['enumerators'],{'ITEM':1,'ALIAS':1})

    def test_ambiguous_definitions_names_attributes_and_requests_refused(self):
        for source in [enum()+enum(10,'(data1) 2'),enum()+enum(),
                       enum().replace(' <2><3>', ''' <2><4>: Abbrev Number: 2 (DW_TAG_enumerator)
    <5> DW_AT_name: (string) ITEM
    <6> DW_AT_const_value: (data1) 2
 <2><3>'''),enum().replace(' <2><3>','    <5> DW_AT_const_value: (data1) 2\n <2><3>')]:
            with self.assertRaises(ValueError):API['parse_enums'](source,['sample'])
        for request in [[],['sample','sample']]:
            with self.assertRaises(ValueError):API['parse_enums'](enum(),request)


if __name__=='__main__':unittest.main()
