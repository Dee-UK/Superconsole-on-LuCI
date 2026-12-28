#!/usr/bin/env python3
"""Finish deferred destruction before the legacy nft core leaves memory."""
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
SOURCE = 'net/netfilter/nf_tables_api.c'
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def corrected(raw):
    pin = json.loads((BASE/'device-after-sets.lock.json').read_text())['files'][SOURCE]['after']
    if sha(raw) != pin: raise ValueError('qualified composed nft API source required')
    before = b'\tcancel_work_sync(&trans_destroy_work);'
    if raw.count(before) != 1: raise ValueError('one module-exit cancellation expected')
    return raw.replace(before, b'\tflush_work(&trans_destroy_work);')


def prepare(source):
    path = source/SOURCE
    before = path.read_bytes(); after = corrected(before)
    path.write_bytes(after)
    return {'version': 1, 'source-file': SOURCE, 'before-sha256': sha(before), 'after-sha256': sha(after),
            'scope': 'Complete deferred destruction after withdrawing producers; no shared ABI/configuration change'}
