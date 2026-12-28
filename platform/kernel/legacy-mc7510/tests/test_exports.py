#!/usr/bin/env python3
"""Positive native symbol evidence must not become a C ABI or module admission."""
import copy
from pathlib import Path
import runpy
import struct
import unittest

API=runpy.run_path(str(Path(__file__).resolve().parents[1]/'tools/inspect-exports.py'))


class Exports(unittest.TestCase):
    def setUp(self):
        self.raw=bytearray(512)
        struct.pack_into('<Q',self.raw,16,1024)
        self.raw[300:311]=b'alpha\0beta\0'
        self.raw[330:334]=b'NET\0'
        for entry,value,name,namespace in [(128,400,300,305),(140,800,306,330)]:
            struct.pack_into('<iii',self.raw,entry,value-entry,name-entry-4,namespace-entry-8)
        self.layout={'entry-format':'native-prel32-value-name-namespace','entry-bytes':12,
            'tables':[{'id':'native','offset':128,'entries':2,'first':'alpha','last':'beta'}]}

    def test_bss_value_relative_offsets_and_namespace_decode(self):
        result=API['decode_tables'](self.raw,self.layout)
        self.assertEqual(result['alpha']['value-offset'],400)
        self.assertEqual(result['beta']['value-offset'],800)
        self.assertEqual(result['beta']['namespace'],'NET')

    def test_bad_table_bounds_overlap_type_and_endpoints_refused(self):
        for key,value in [('offset',-4),('offset',129),('offset',504),('entries',True),
                          ('entries',0),('entries',1000001),('first','wrong'),('last','wrong')]:
            layout=copy.deepcopy(self.layout);layout['tables'][0][key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError): API['decode_tables'](self.raw,layout)
        layout=copy.deepcopy(self.layout);layout['tables'].append(copy.deepcopy(layout['tables'][0]))
        with self.assertRaises(ValueError):API['decode_tables'](self.raw,layout)
        layout['tables'][1]['id']='another'
        with self.assertRaises(ValueError):API['decode_tables'](self.raw,layout)

    def test_bad_string_value_order_and_duplicate_export_refused(self):
        for offset,value in [(128,2000),(132,-1000),(136,1<<30),(144,300-144)]:
            raw=bytearray(self.raw);struct.pack_into('<i',raw,offset,value)
            with self.subTest(offset=offset),self.assertRaises(ValueError):API['decode_tables'](raw,self.layout)
        raw=bytearray(self.raw);raw[300:306]=b'9bad!\0'
        with self.assertRaises(ValueError):API['decode_tables'](raw,self.layout)
        raw=bytearray(self.raw);struct.pack_into('<i',raw,144,300-144)
        with self.assertRaises(ValueError):API['decode_tables'](raw,self.layout)

    def test_positive_witness_does_not_admit_module_or_infer_absence(self):
        exports=API['decode_tables'](self.raw,self.layout)
        result=API['correlate'](exports,{'alpha':400},['alpha','beta','missing'])
        self.assertTrue(result['alpha']['kallsyms-value-corroborated'])
        self.assertFalse(result['alpha']['module-abi-qualification-claimed'])
        self.assertFalse(result['beta']['kallsyms-value-corroborated'])
        self.assertEqual(result['missing']['status'],'not-observed-in-verified-native-tables')
        self.assertIn('not inventoried',result['missing']['meaning'])
        with self.assertRaises(ValueError):API['correlate'](exports,{'alpha':404},['alpha'])

    def test_requested_api_and_changed_image_refused(self):
        for names in [[],['alpha','alpha'],['bad;name'],['alpha\0']]:
            with self.assertRaises(ValueError):API['correlate']({}, {},names)
        with self.assertRaises(ValueError):API['inspect'](bytes(self.raw),['alpha'])


if __name__=='__main__':unittest.main()
