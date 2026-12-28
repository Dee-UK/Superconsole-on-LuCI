#!/usr/bin/env python3
"""Read explicit structure/member and enum facts from a compiler reference only."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

DIE = re.compile(r'^ <(\d+)><([0-9a-f]+)>: Abbrev Number: \d+(?: \((DW_TAG_\w+)\))?$')
ATTR = re.compile(r'^\s+<[0-9a-f]+>\s+DW_AT_(\w+)\s*:\s*(.*)$')


def string(value):
    if value.startswith('(string) '): return value[9:]
    if value.startswith('(strp) ') and '): ' in value: return value.split('): ', 1)[1]
    return None


def constant(value):
    match = re.fullmatch(r'\((?:data[1248]|udata|implicit_const)\) (\d+)', value)
    return int(match[1]) if match else None


def die_nodes(text):
    if len(text) > 64*1024*1024:
        raise ValueError('bounded compiler debug information required')
    nodes = []; current = None; seen = set()
    for line in text.splitlines():
        match = DIE.fullmatch(line)
        if match:
            offset = int(match[2], 16)
            if offset in seen: raise ValueError('duplicate DIE offset')
            seen.add(offset)
            current = {'depth': int(match[1]), 'tag': match[3], 'attributes': {}}
            nodes.append(current)
        else:
            match = ATTR.fullmatch(line)
            if match and current:
                if match[1] in current['attributes']: raise ValueError('duplicate DIE attribute')
                current['attributes'][match[1]] = match[2]
    return nodes


def parse(text, requested):
    if not requested or len(set(requested)) != len(requested):
        raise ValueError('bounded distinct type requests required')
    nodes = die_nodes(text)
    result = {}
    for wanted in requested:
        found = []
        for i, node in enumerate(nodes):
            attrs = node['attributes']
            if node['tag'] != 'DW_TAG_structure_type' or string(attrs.get('name', '')) != wanted:
                continue
            size = constant(attrs.get('byte_size', ''))
            if size is None: continue  # Incomplete declaration, not an inferred size.
            members = {}; unresolved = []
            for child in nodes[i+1:]:
                if child['depth'] <= node['depth']: break
                if child['depth'] != node['depth']+1 or child['tag'] != 'DW_TAG_member': continue
                values = child['attributes']; name = string(values.get('name', ''))
                if not name: continue  # Anonymous aggregates are not flattened.
                if name in members or name in unresolved: raise ValueError('ambiguous direct member')
                offset = constant(values.get('data_member_location', ''))
                if offset is None or 'bit_size' in values or 'data_bit_offset' in values:
                    unresolved.append(name)
                elif offset >= size:
                    raise ValueError('direct member outside compiler type')
                else: members[name] = offset
            found.append({'byte-size': size, 'direct-members': members, 'unresolved-or-bit-members': unresolved})
        if found and any(n != found[0] for n in found): raise ValueError('conflicting compiler type definitions')
        result[wanted] = found[0] if found else {'status': 'not-observed-in-this-reference'}
    return result


def parse_enums(text, requested):
    """Read direct nonnegative enumerators; never infer missing/signed values."""
    if not requested or len(set(requested)) != len(requested):
        raise ValueError('bounded distinct enum requests required')
    nodes = die_nodes(text); result = {}
    for wanted in requested:
        found = []
        for i,node in enumerate(nodes):
            attrs = node['attributes']
            if node['tag'] != 'DW_TAG_enumeration_type' or string(attrs.get('name','')) != wanted:
                continue
            size = constant(attrs.get('byte_size',''))
            if size is None: continue
            values = {}; unresolved = []
            for child in nodes[i+1:]:
                if child['depth'] <= node['depth']: break
                if child['depth'] != node['depth']+1 or child['tag'] != 'DW_TAG_enumerator': continue
                name = string(child['attributes'].get('name',''))
                if not name or name in values or name in unresolved:
                    raise ValueError('ambiguous compiler enumerator')
                value = constant(child['attributes'].get('const_value',''))
                if value is None: unresolved.append(name)
                else: values[name] = value
            found.append({'byte-size':size,'enumerators':values,'unresolved-enumerators':unresolved})
        if found and any(n != found[0] for n in found):
            raise ValueError('conflicting compiler enum definitions')
        result[wanted] = found[0] if found else {'status':'not-observed-in-this-reference'}
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--object', type=Path, required=True)
    parser.add_argument('--readelf', type=Path, required=True)
    parser.add_argument('--type', action='append', required=True, dest='types')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists(): raise ValueError('preserve earlier compiler evidence')
    raw = args.object.read_bytes()
    output = subprocess.run([str(args.readelf), '--debug-dump=info', '--wide', str(args.object)],
                            capture_output=True, text=True, check=True, timeout=30)
    result = {'version': 1, 'scope': 'Existing upstream-header compiler DWARF, never retained target type proof',
              'object-sha256': hashlib.sha256(raw).hexdigest(), 'types': parse(output.stdout, args.types),
              'whole-target-layout-qualified': False, 'hardware-accessed': False, 'new-module-admission': False}
    args.out.write_text(json.dumps(result, indent=2)+'\n')
