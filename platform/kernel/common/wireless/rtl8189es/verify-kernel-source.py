#!/usr/bin/env python3
"""Verify the complete RTL plus shared native EEPROM source chain, without writes."""
import argparse
import json
from pathlib import Path
import runpy

BASE = Path(__file__).resolve().parent
SOURCE = runpy.run_path(str(BASE.parents[1] / 'source/compose.py'))


def verify(tree, rtl, wireless, lock, wireless_lock):
    if rtl['linux-input-inventory-sha256'] != lock['linux-input-inventory-sha256'] or \
       rtl['driver-input-inventory-sha256'] != lock['driver-input-inventory-sha256'] or \
       rtl['linux-output-inventory-sha256'] != lock['linux-output-inventory-sha256'] or \
       rtl['parents'] != lock['parents'] or rtl['selection-kconfig-sha256'] != lock['selection-kconfig-sha256']:
        raise ValueError('RTL intermediate source receipt differs')
    expected = {'version': 1, 'soc': 'mt6990', 'property': 'mediatek,eeprom-firmware',
        'files': wireless_lock['sources']['mt6990'], 'legacy-source-selection-unchanged': True,
        'default-eeprom-minimum-size-checked': True, 'hardware-qualified': False, 'deployment-authorised': False}
    if wireless != expected:
        raise ValueError('native EEPROM preparation receipt differs')
    actual = SOURCE['inventory'](tree)
    if len(actual) != lock['linux-output-entries'] or \
       SOURCE['identity'](actual) != lock['linux-with-native-eeprom-inventory-sha256']:
        raise ValueError('complete prepared Linux source differs')
    intermediate = dict(actual)
    for name, row in expected['files'].items():
        if actual.get(name, {}).get('type') != 'file' or actual[name]['sha256'] != row['after']:
            raise ValueError('native EEPROM source postimage differs')
        intermediate[name] = {**actual[name], 'sha256': row['before']}
    if SOURCE['identity'](intermediate) != lock['linux-output-inventory-sha256']:
        raise ValueError('source changes outside the declared EEPROM stage')
    return {'version': 1, 'scope': 'Complete pinned Linux + RTL + shared native EEPROM source chain',
        'linux-input-inventory-sha256': lock['linux-input-inventory-sha256'],
        'rtl-intermediate-inventory-sha256': lock['linux-output-inventory-sha256'],
        'complete-prepared-inventory-sha256': SOURCE['identity'](actual),
        'source-entries': len(actual), 'shared-eeprom-files': expected['files'],
        'undeclared-source-changes': False, 'hardware-qualified': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'rtl-receipt', 'wireless-receipt', 'receipt'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    if args.receipt.exists():raise ValueError('complete source receipt exists')
    result = verify(args.tree, json.loads(args.rtl_receipt.read_text()), json.loads(args.wireless_receipt.read_text()),
                    json.loads((BASE / 'integration.lock.json').read_text()),
                    json.loads((BASE.parent / 'source.lock.json').read_text()))
    args.receipt.write_text(json.dumps(result, indent=2) + '\n')
