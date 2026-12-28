#!/usr/bin/env python3
"""Prepare native physical-radio/callback, identity and telemetry repairs."""
import argparse
import json
from pathlib import Path
import runpy

BASE = Path(__file__).resolve().parent
CORE = runpy.run_path(str(BASE / 'prepare-calibration.py'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'tree', 'receipt'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    if args.receipt.exists():
        raise ValueError('native stack receipt already exists')
    lock = json.loads((BASE / 'native.source.lock.json').read_text())
    if CORE['sha']((BASE / 'calibration/contract-v1.json').read_bytes()) != lock['calibration-contract-sha256']:
        raise ValueError('mandatory calibration contract differs')
    operations = json.loads((BASE / 'native-operations.json').read_text())
    headers = {'include/rtl8189es_station.h': (BASE / 'native/rtl8189es_station.h').read_bytes()}
    receipt = CORE['prepare'](args.source, args.tree, lock, operations, headers)
    receipt.update({'scope': 'Native cfg80211 callback/physical-radio lifetime, VIF/physical identity and station/channel telemetry source preparation',
                    'mandatory-calibration-retained': True,
                    'one-shared-wiphy-per-physical-sdio-function': True,
                    'model-qualification': 'Required actual-source callback/identity/station boundary regressions; not new hardware acceptance'})
    args.receipt.write_text(json.dumps(receipt, indent=2) + '\n')
