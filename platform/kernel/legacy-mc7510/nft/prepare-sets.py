#!/usr/bin/env python3
"""Apply sealed set backport inputs with exact contexts and complete source pins."""
import argparse
import hashlib
import json
from pathlib import Path
import re

BASE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
HUNK = re.compile(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@[^\n]*\n$')


def filename(line, prefix):
    if not line.startswith(prefix):
        raise ValueError('missing unified file header')
    name = line[len(prefix):].removesuffix('\n')
    if (not re.fullmatch(r'[A-Za-z0-9_./+-]+', name)
            or any(part in ('', '.', '..') for part in name.split('/'))):
        raise ValueError('unsafe unified source path')
    return name


def apply(texts, raw):
    lines = raw.decode('utf-8').splitlines(keepends=True)
    result = dict(texts); seen = set(); i = 0
    while i < len(lines):
        created = lines[i] == '--- /dev/null\n'
        oldname = None if created else filename(lines[i], '--- a/')
        i += 1
        if i == len(lines): raise ValueError('truncated unified file header')
        name = filename(lines[i], '+++ b/'); i += 1
        if (name in seen or name not in result or (oldname is not None and oldname != name)
                or (result[name] is None) != created):
            raise ValueError('unexpected, duplicate or conflicting unified file')
        seen.add(name); body = [] if created else result[name].splitlines(keepends=True)
        delta = 0; end = 0; hunks = 0
        while i < len(lines) and lines[i].startswith('@@ '):
            match = HUNK.fullmatch(lines[i]); i += 1
            if not match: raise ValueError('malformed unified range')
            start, count, newstart, newcount = [int(x) if x is not None else 1 for x in match.groups()]
            if not count and not newcount:
                raise ValueError('empty unified hunk')
            if created and (hunks or start != 0 or count != 0 or newstart != 1):
                raise ValueError('new source must be one complete insertion')
            old, new = [], []
            while len(old) < count or len(new) < newcount:
                if i >= len(lines) or not lines[i] or lines[i][0] not in ' +-':
                    raise ValueError('truncated or malformed unified hunk')
                line = lines[i]; i += 1
                if line[0] in ' -': old.append(line[1:])
                if line[0] in ' +': new.append(line[1:])
                if len(old) > count or len(new) > newcount:
                    raise ValueError('unified hunk count overflow')
            pos = (start-1 if count else start)+delta
            if not (end <= pos <= len(body) and body[pos:pos+count] == old):
                # Exact context relocation is permitted. No dropped context,
                # fuzz, whitespace changes or ambiguous matching is accepted.
                positions = [p for p in range(end, len(body)-count+1) if body[p:p+count] == old] if old else []
                if len(positions) != 1:
                    raise ValueError('unified context absent or ambiguous')
                pos = positions[0]
            body[pos:pos+count] = new
            delta = pos-(start-1 if count else start)+len(new)-len(old)
            end = pos+len(new); hunks += 1
        if not hunks: raise ValueError('empty unified source change')
        result[name] = ''.join(body)
    return result, seen


def prepare(root, patches, lock):
    if lock.get('version') != 1 or not lock.get('stages'):
        raise ValueError('unsupported set source lock')
    if lock['namespace-source-lock-sha256'] != sha((BASE/'namespace-source.lock.json').read_bytes()):
        raise ValueError('different namespace input stage')
    before = {}
    for name, pin in lock['inputs'].items():
        filename('+++ b/'+name+'\n', '+++ b/')
        p = root/name
        if any(q.is_symlink() for q in [p, *p.parents]):
            raise ValueError('set source symlink refused')
        if pin is None:
            if p.exists(): raise ValueError('new set source would overwrite an input')
            before[name] = None
        else:
            if not p.is_file() or sha(p.read_bytes()) != pin:
                raise ValueError('set source preimage differs: '+name)
            before[name] = p.read_text()
    current = dict(before); observed = []
    for stage in lock['stages']:
        p = patches/stage['patch']
        if (p.name != stage['patch'] or any(q.is_symlink() for q in [p, *p.parents])
                or sha(p.read_bytes()) != stage['patch-sha256']):
            raise ValueError('sealed set patch differs')
        after, changed = apply(current, p.read_bytes())
        if changed != set(stage['files']): raise ValueError('set patch file inventory differs')
        for name, pins in stage['files'].items():
            prev = current[name].encode() if current[name] is not None else None
            if (None if prev is None else sha(prev)) != pins['before'] or sha(after[name].encode()) != pins['after']:
                raise ValueError('set stage complete pre/postimage differs: '+name)
        current = after; observed.append(stage)
    # Neither stage can leave a partial update if a later input fails validation.
    for name, text in current.items():
        if text is None: raise ValueError('unresolved set input')
    for name, text in current.items(): (root/name).write_text(text)
    return {'version': 1, 'source-lock-sha256': sha((BASE/'sets-source.lock.json').read_bytes()),
            'stages': observed, 'allocation-free-finalization-source': True,
            'scope': 'Recovered bounded concatenated interval membership and clone finalization source only',
            'new-module-admission': False, 'full-fw4-qualified': False,
            'kernel-replacement': False, 'hardware-accessed': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['source', 'patches', 'out']: p.add_argument('--'+name, type=Path, required=True)
    a = p.parse_args()
    if a.out.exists(): raise ValueError('preserve existing set source receipt')
    result = prepare(a.source, a.patches, json.loads((BASE/'sets-source.lock.json').read_text()))
    a.out.write_text(json.dumps(result, indent=2)+'\n')
