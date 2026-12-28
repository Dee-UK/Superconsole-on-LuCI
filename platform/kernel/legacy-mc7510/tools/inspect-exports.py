#!/usr/bin/env python3
"""Correlate positive retained-host export witnesses; never admit external modules."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import struct

BASE = Path(__file__).resolve().parents[1]
IMAGE = runpy.run_path(str(BASE / 'tools/inspect-image.py'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def native_string(raw, offset, namespace=False):
    if not 64 <= offset < len(raw):
        raise ValueError('native export string outside raw Image')
    end = raw.find(b'\0', offset, min(len(raw), offset + 256))
    if end < 0:
        raise ValueError('unterminated native export string')
    value = raw[offset:end]
    pattern = rb'[A-Za-z_0-9]*' if namespace else rb'[A-Za-z_][A-Za-z_0-9.]*'
    if not re.fullmatch(pattern, value):
        raise ValueError('invalid native export string')
    return value.decode('ascii')


def decode_tables(raw, layout):
    if (layout['entry-format'] != 'native-prel32-value-name-namespace'
            or layout['entry-bytes'] != 12 or not layout['tables'] or len(raw) < 64):
        raise ValueError('unsupported native export layout')
    image_size = struct.unpack_from('<Q', raw, 16)[0]
    if not len(raw) <= image_size <= 512 * 1024 * 1024:
        raise ValueError('invalid retained Image span')
    exports, spans, table_ids = {}, [], set()
    for table in layout['tables']:
        offset, count = table['offset'], table['entries']
        if (type(offset) is not int or type(count) is not int or offset < 64 or offset % 4
                or not 1 <= count <= 1000000 or offset + count * 12 > len(raw)
                or table['id'] in table_ids):
            raise ValueError('invalid native export table bounds/identity')
        end = offset + count * 12
        if any(offset < b and a < end for a,b in spans):
            raise ValueError('overlapping native export tables')
        spans.append((offset,end)); table_ids.add(table['id'])
        names = []
        for index in range(count):
            entry = offset + index * 12
            value_rel, name_rel, namespace_rel = struct.unpack_from('<iii', raw, entry)
            value = entry + value_rel
            name = native_string(raw, entry + 4 + name_rel)
            namespace = native_string(raw, entry + 8 + namespace_rel, True)
            if not 64 <= value < image_size or name in exports or (names and name <= names[-1]):
                raise ValueError('invalid native export value/order/uniqueness')
            names.append(name)
            exports[name] = {'entry-offset':entry, 'value-offset':value, 'namespace':namespace, 'table':table['id']}
        if names[0] != table['first'] or names[-1] != table['last']:
            raise ValueError('native export table endpoint differs')
    return exports


def correlate(exports, symbols, requested):
    if (not isinstance(requested,list) or not requested or len(set(requested)) != len(requested)
            or any(not isinstance(n,str) or not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9.]*',n) for n in requested)):
        raise ValueError('invalid or duplicate requested API names')
    result = {}
    for name in sorted(requested):
        entry = exports.get(name)
        if entry is None:
            result[name] = {'status':'not-observed-in-verified-native-tables',
                'meaning':'No positive native export witness; runtime/external-module providers are not inventoried'}
        else:
            witness = symbols.get(name)
            if witness is not None and witness != entry['value-offset']:
                raise ValueError('native export conflicts with kallsyms value')
            result[name] = {**entry, 'status':'native-export-observed',
                'kallsyms-value-corroborated':witness is not None,
                'module-abi-qualification-claimed':False}
    return result


def inspect(raw, requested, module=None):
    reference = json.loads((BASE / 'reference.lock.json').read_text())
    image = IMAGE['inspect'](raw, reference['kernel'])
    _, config = IMAGE['config_from_image'](raw)
    for name in ['CONFIG_KALLSYMS','CONFIG_KALLSYMS_UNCOMPRESSED','CONFIG_KALLSYMS_BASE_RELATIVE','CONFIG_HAVE_ARCH_PREL32_RELOCATIONS']:
        if config.get(name) != 'y': raise ValueError('native symbol representation differs')
    if config.get('CONFIG_KALLSYMS_ABSOLUTE_PERCPU','n') != 'n':
        raise ValueError('absolute per-CPU symbol offsets need separate interpretation')
    legacy = runpy.run_path(str(BASE / 'tools/retained-symbols.py'))
    legacy_config, symbols, offsets = legacy['inspect'](raw)
    layout = json.loads((BASE / 'export-layout.lock.json').read_text())
    if (layout['version'] != 1 or sha(raw) != layout['image-sha256']
            or len(offsets) != layout['symbol-count'] or legacy_config.get('CONFIG_MODVERSIONS') != config.get('CONFIG_MODVERSIONS')):
        raise ValueError('retained export source/config identity differs')
    exports = decode_tables(raw, layout)
    result = {'version':1, 'scope':'Positive retained-host API/export evidence only',
        'image-sha256':image['image-sha256'], 'image-bytes':len(raw),
        'embedded-config-sha256':image['embedded-config-sha256'],
        'export-layout-sha256':sha((BASE/'export-layout.lock.json').read_bytes()),
        'type-layout-recovery-inputs':{s:config.get(s,'absent') for s in
            ['CONFIG_DEBUG_INFO_BTF','CONFIG_IKHEADERS','CONFIG_KALLSYMS_ALL']},
        'kallsyms-entries-validated':len(offsets), 'native-table-entries-decoded':len(exports),
        'gpl-table-classification':'unverified; no licence admission inferred',
        'selected-api':correlate(exports,symbols,requested),
        'incomplete-kallsyms-absence-is-not-unsupported-capability':True,
        'runtime-module-exports-inventoried':False, 'symbol-crc-validations':0,
        'matching-generated-headers-available':False, 'new-module-admission':False,
        'kernel-replacement':False, 'firmware-assembly-admitted':False,
        'hardware-accessed':False, 'deployment-authorised':False}
    if module is not None:
        api = runpy.run_path(str(BASE.parent / 'common/tools/verify-cohort.py'))
        strong, weak, info = api['unversioned_module'](module)
        if info.get('vermagic') != [reference['minimal-module']['vermagic']]:
            raise ValueError('module release metadata differs from retained host')
        imports = sorted(strong | weak)
        if not imports: raise ValueError('module import evidence absent')
        result['module-import-evidence'] = {'sha256':sha(module), 'bytes':len(module),
            'strong':sorted(strong),'weak':sorted(weak), 'imports':correlate(exports,symbols,imports),
            'positive-symbol-resolution-is-not-module-abi-admission':True,
            'new-module-admission':False}
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image',type=Path,required=True)
    p.add_argument('--api',type=Path,default=BASE/'reference-api-v1.json')
    p.add_argument('--module',type=Path)
    p.add_argument('--out',type=Path,required=True)
    a = p.parse_args()
    if a.out.exists() or any(f.is_symlink() for f in [a.image,*a.image.parents]):
        raise ValueError('existing output or image symlink')
    request = json.loads(a.api.read_text())
    if request.get('version') != 1: raise ValueError('unsupported requested API version')
    result = inspect(a.image.read_bytes(),request['symbols'],a.module.read_bytes() if a.module else None)
    a.out.write_text(json.dumps(result,indent=2)+'\n')
