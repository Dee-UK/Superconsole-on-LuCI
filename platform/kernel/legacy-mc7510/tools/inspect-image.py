#!/usr/bin/env python3
"""Inspect the exact retained host Image; never qualify a replacement or new module."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zlib

BASE = Path(__file__).resolve().parents[1]
CONFIG_LIMIT = 4 * 1024 * 1024
SYMBOLS = (
    'ARM64', 'MODULES', 'MODULE_UNLOAD', 'MODVERSIONS', 'MODULE_SIG',
    'MODULE_SIG_FORCE', 'IKCONFIG', 'IKCONFIG_PROC', 'KALLSYMS',
    'KALLSYMS_ALL', 'KALLSYMS_BASE_RELATIVE', 'KALLSYMS_ABSOLUTE_PERCPU',
    'NETFILTER', 'NETFILTER_XTABLES', 'NF_CONNTRACK', 'NF_NAT', 'NF_TABLES',
    'NFT_NAT', 'NF_FLOW_TABLE', 'NF_FLOW_TABLE_HW', 'BRIDGE',
    'BRIDGE_NETFILTER', 'VLAN_8021Q', 'PPP', 'PPPOE', 'PPPOL2TP', 'TUN',
    'CFG80211', 'MAC80211', 'NVMEM', 'WATCHDOG', 'LEDS_CLASS',
)


def config_from_image(raw):
    if raw.count(b'IKCFG_ST') != 1 or raw.count(b'IKCFG_ED') != 1:
        raise ValueError('one unambiguous embedded configuration required')
    start, end = raw.index(b'IKCFG_ST') + 8, raw.index(b'IKCFG_ED')
    if end <= start:
        raise ValueError('invalid configuration marker order')
    stream = zlib.decompressobj(31)
    try:
        decoded = stream.decompress(raw[start:end], CONFIG_LIMIT + 1)
    except zlib.error as exc:
        raise ValueError('invalid embedded gzip configuration') from exc
    if (len(decoded) > CONFIG_LIMIT or not stream.eof or
            stream.unused_data or stream.unconsumed_tail):
        raise ValueError('configuration exceeds bound, is incomplete or has trailing data')
    try:
        text = decoded.decode('utf-8')
    except UnicodeDecodeError as exc:
        raise ValueError('configuration is not UTF-8') from exc
    if '\0' in text or not text.endswith('\n'):
        raise ValueError('invalid native configuration text')
    config = {}
    for line in text.splitlines():
        active = re.fullmatch(r'(CONFIG_[A-Za-z0-9_]+)=(.+)', line)
        inactive = re.fullmatch(r'# (CONFIG_[A-Za-z0-9_]+) is not set', line)
        if not active and not inactive:
            if line.startswith('CONFIG_') or line.startswith('# CONFIG_'):
                raise ValueError('malformed configuration assignment')
            continue
        key, value = (active.group(1), active.group(2)) if active else (inactive.group(1), 'n')
        if key in config:
            raise ValueError('duplicate configuration assignment')
        config[key] = value
    return decoded, config


def inspect(raw, reference):
    digest = hashlib.sha256(raw).hexdigest()
    if (digest != reference['retained-image-sha256'] or
            len(raw) != reference['retained-image-bytes']):
        raise ValueError('not the exact retained reference Image')
    if len(raw) < 64 or raw[56:60] != b'ARMd':
        raise ValueError('native ARM64 Image header required')
    version = reference['version'].encode('ascii')
    if not re.search(rb'Linux version ' + re.escape(version) + rb' ', raw):
        raise ValueError('retained kernel version banner missing')
    decoded, config = config_from_image(raw)
    if config.get('CONFIG_ARM64') != 'y' or config.get('CONFIG_IKCONFIG') != 'y':
        raise ValueError('native architecture/configuration evidence differs')
    return {
        'contract-version': 1,
        'scope': 'Exact preserved raw host Image and selected embedded configuration inspection only',
        'kernel-version': reference['version'],
        'image-sha256': digest, 'image-bytes': len(raw),
        'embedded-config-sha256': hashlib.sha256(decoded).hexdigest(),
        'embedded-config-bytes': len(decoded),
        'config': {'CONFIG_' + name: config.get('CONFIG_' + name, 'absent') for name in SYMBOLS},
        'absent-symbol-meaning': 'No assignment in this retained configuration; not an inferred disabled symbol or runtime capability',
        'module-config-scope': 'Embedded Kbuild selection only; not a runtime inventory or acceptance of external compatibility modules',
        'boot-signature-verification': False,
        'module-signature-policy-scope': 'MODULE_SIG settings are distinct from the retained signed boot-container policy',
        'matching-zte-generated-headers-available': reference['matching-zte-generated-headers-available'],
        'symbol-crc-validations': 0,
        'new-module-admission': False, 'kernel-replacement': False,
        'firmware-assembly-admitted': False,
        'hardware-accessed': False, 'deployment-authorised': False,
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or any(p.is_symlink() for p in (args.image, *args.image.parents)):
        raise ValueError('existing output or symlink evidence input')
    lock = json.loads((BASE / 'reference.lock.json').read_text())
    result = inspect(args.image.read_bytes(), lock['kernel'])
    args.output.write_text(json.dumps(result, indent=2) + '\n')
