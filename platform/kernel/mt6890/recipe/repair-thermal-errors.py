#!/usr/bin/env python3
"""Preserve PMIC thermal acquisition errors instead of reporting a cold sample."""
import argparse
import hashlib
import json
from pathlib import Path
NAME = 'drivers/thermal/mediatek/pmic_temp.c'
BEFORE = '47d68f0d8ad318528f6c4d2bd7f965851647389536b420ee9c90075b4477fa79'

def transform(raw):
    changes = [
        (b'\tif (efuse->pmic_get_efuse(dev, efuse, cali) < 0)\n\t\treturn -1;',
         b'\tint ret = efuse->pmic_get_efuse(dev, efuse, cali);\n\n\tif (ret < 0)\n\t\treturn ret;'),
        (b'\t*temp = -127000;\n\tif ((iio_chan_id', b'\tif ((iio_chan_id'),
        (b'\t\t*temp = -127000;\n\t\treturn 0;', b'\t\treturn -EINVAL;'),
        (b'\t\t*temp = -127000;\n\t\tdev_info(temp_info->dev, "temp = %d\\n", *temp);\n\t\treturn 0;', b'\t\treturn ret;'),
    ]
    for old, new in changes:
        if raw.count(old) != 1:
            raise ValueError('thermal error-path anchor differs')
        raw = raw.replace(old, new)
    return raw

def repair(tree, receipt):
    p = tree / NAME
    if receipt.exists() or any(q.is_symlink() for q in [p, *p.parents]):
        raise ValueError('existing receipt or symlink')
    raw = p.read_bytes()
    if hashlib.sha256(raw).hexdigest() != BEFORE:
        raise ValueError('thermal preimage differs')
    result = transform(raw)
    p.write_bytes(result)
    receipt.write_text(json.dumps({'path': NAME, 'before': BEFORE,
        'after': hashlib.sha256(result).hexdigest(),
        'scope': 'preserve efuse/ADC errno; unsupported channel EINVAL; no synthetic successful cold sample'}, indent=2)+'\n')

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree', type=Path, required=True)
    p.add_argument('--receipt', type=Path, required=True)
    a = p.parse_args(); repair(a.tree, a.receipt)
