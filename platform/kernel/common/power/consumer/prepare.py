#!/usr/bin/env python3
"""Prepare an opt-in native power-domain consumer; never enable it in a cohort."""
import argparse
import hashlib
import json
from pathlib import Path
import re

BASE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def function(text, name):
    heads = list(re.finditer(r'(?m)^static (?:int|void) ' + re.escape(name) + r'\(', text))
    if len(heads) != 1:
        raise ValueError('native power consumer function differs')
    start = heads[0].start()
    end = text.find('\n}\n', start)
    if end < 0:
        raise ValueError('native function boundary differs')
    return text[start:end + 3]


def transform(raw):
    lock = json.loads((BASE / 'source.lock.json').read_text())
    helper = (BASE / 'lifecycle.inc').read_bytes()
    if sha(raw) != lock['before'] or sha(helper) != lock['lifecycle-sha256']:
        raise ValueError('power consumer preimage/helper differs')
    text = raw.decode()
    anchor = '#include <linux/of_platform.h>\n'
    if text.count(anchor) != 1:
        raise ValueError('native platform include context differs')
    text = text.replace(anchor, anchor + '#include <linux/platform_device.h>\n', 1)
    for name in ['bring_up_probe', 'bring_up_remove']:
        text = text.replace(function(text, name), function(helper.decode(), name), 1)
    result = text.encode()
    if sha(result) != lock['after']:
        raise ValueError('power consumer postimage differs')
    return result


def prepare(tree, receipt):
    lock = json.loads((BASE / 'source.lock.json').read_text())
    source = tree / lock['source']
    if receipt.exists() or any(p.is_symlink() for p in (source, *source.parents)):
        raise ValueError('existing evidence or source symlink')
    raw = transform(source.read_bytes())
    source.write_bytes(raw)
    receipt.write_text(json.dumps({
        'version': 1, 'source': lock['source'], 'before': lock['before'],
        'after': lock['after'], 'kbuild-selection-changed': False,
        'cohort-selection-changed': False, 'hardware-qualified': False,
    }, indent=2) + '\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree', type=Path, required=True)
    p.add_argument('--receipt', type=Path, required=True)
    a = p.parse_args()
    prepare(a.tree, a.receipt)
