#!/usr/bin/env python3
"""Reject compiler/tuple disagreements and incomplete offline execution logs."""
from pathlib import Path
import runpy
import struct
import unittest
from unittest.mock import patch

API = runpy.run_path(str(Path(__file__).resolve().parents[1]/'nft/packet/check-tuple.py'))


class TupleGuards(unittest.TestCase):
    def test_probe_requires_every_native_field_and_exact_inventory(self):
        fields = {'tuple.size':40,'tuple.src_port':16,'tuple.l3num':18,'tuple.dst':20,
                  'tuple.dst_port':36,'tuple.protocol':38,'tuple.direction':39}
        order = ['unrelated',*fields]
        values = [123,*fields.values()]

        def check(items, names=order):
            blob = struct.pack('<'+'Q'*len(items),*items)
            with patch.dict(API['EXT']['RELEASE']['CORE']['ELF'],{'sections':lambda _: {'.sc_packet_layout':blob}}):
                return API['layout'](b'synthetic-probe',names,{'fields':fields})

        self.assertEqual(check(values),fields)
        for index in range(1,len(values)):
            bad = list(values);bad[index] += 1
            with self.subTest(field=order[index]),self.assertRaises(ValueError):check(bad)
        for items,names in [(values[:-1],order),(values,order[:-1]),(values,['unrelated',*list(fields)[:-1],'tuple.size'])]:
            with self.assertRaises(ValueError):check(items,names)

    def test_only_complete_unambiguous_success_log_admitted(self):
        log = '\n'.join(API['MARKERS'])+'\n';API['validate_log'](log)
        for marker in API['MARKERS']:
            for bad in [log.replace(marker,''),log+marker+'\n',log.replace(marker,'prefix '+marker)]:
                with self.assertRaises(ValueError):API['validate_log'](bad)
        for bad in ['FAIL','EXCEPTION','UNEXPECTED']:
            with self.assertRaises(ValueError):API['validate_log'](log+bad)


if __name__ == '__main__':unittest.main()
