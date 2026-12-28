#!/usr/bin/env python3
"""Run exact pinned lifecycle bodies with modeled allocation/RCU boundaries."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent
NAMES = ['nft_pipapo_prepare', 'nft_pipapo_commit', 'nft_pipapo_abort', 'nft_pipapo_destroy']
sha = lambda b: hashlib.sha256(b).hexdigest()


def body(text, name):
    matches = list(re.finditer(r'^static (?:int|void) '+re.escape(name)+r'\(', text, re.M))
    if len(matches) != 1: raise ValueError('one lifecycle function required: '+name)
    start = matches[0].start(); brace = text.index('{', matches[0].end()); i = brace+1; depth = 1
    while depth:
        if i >= len(text): raise ValueError('unbalanced lifecycle function')
        depth += (text[i] == '{')-(text[i] == '}'); i += 1
    return start, i


def check(source, sanitize=True):
    raw = source.read_bytes(); lock = json.loads((BASE/'sets-source.lock.json').read_text())
    expected = lock['stages'][-1]['files']['net/netfilter/nft_set_pipapo.c']['after']
    if sha(raw) != expected: raise ValueError('actual set source differs from sealed final stage')
    generated = raw.decode(); template = (BASE/'set-lifecycle.inc').read_text()
    for name in NAMES:
        actual = name+'_body' if name in ['nft_pipapo_commit', 'nft_pipapo_abort'] else name
        a, b = body(generated, actual); c, d = body(template, name)
        if generated[a:b].replace(actual+'(', name+'(', 1) != template[c:d]:
            raise ValueError('fixture would not exercise actual generated body: '+name)
    return {'version': 1, 'source-sha256': sha(raw),
            'actual-generated-bodies-equal-fixture': NAMES, **exercise(template, sanitize)}


def exercise(template, sanitize=True):
    """Public template regression; only check() claims generated-source equality."""
    changes = [('nft_pipapo_prepare', 'if (IS_ERR(clone))', 'if (false)'),
               ('nft_pipapo_commit', 'rcu_assign_pointer(priv->match, clone);', 'rcu_assign_pointer(priv->match, old);'),
               ('nft_pipapo_commit', 'if (!priv->dirty)', 'if (priv->dirty)'),
               ('nft_pipapo_abort', 'priv->clone = NULL;', '/* omitted clear */'),
               ('nft_pipapo_destroy', 'rcu_barrier();', 'if (false) rcu_barrier();'),
               ('nft_pipapo_destroy', 'clone ? clone : match', 'match')]
    variants = [('actual', template)]
    for i, (name, before, after) in enumerate(changes):
        a, b = body(template, name); fragment = template[a:b]
        if fragment.count(before) != 1: raise ValueError('unsafe mutation anchor differs')
        variants.append(('unsafe-'+str(i), template[:a]+fragment.replace(before, after)+template[b:]))
    fixture = (BASE/'set-lifecycle-model.c').read_text()
    if fixture.count('/* SOURCE_LIFECYCLE */') != 1: raise ValueError('fixture insertion differs')
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        for name, routines in variants:
            c = root/(name+'.c'); exe = root/name
            c.write_text(fixture.replace('/* SOURCE_LIFECYCLE */', routines))
            cmd = ['cc', '-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror', '-fno-omit-frame-pointer']
            if sanitize: cmd += ['-fsanitize=address,undefined']
            built = subprocess.run(cmd+[str(c), '-o', str(exe)], capture_output=True, text=True, timeout=30)
            if built.returncode: raise ValueError('lifecycle fixture failed compilation: '+name+'\n'+built.stderr)
            run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            if name == 'actual':
                if run.returncode or run.stdout != 'PASS 4096 exact lifecycle cases; modeled allocation/RCU boundaries only\n':
                    raise ValueError('actual lifecycle fixture failed\n'+run.stdout+run.stderr)
            elif run.returncode == 0 or 'FAIL line' not in run.stderr:
                raise ValueError('unsafe lifecycle mutation escaped or failed for an unrelated reason: '+name)
    return {'actual-routine-cases': 4096,
            'unsafe-lifecycle-mutations-rejected': len(changes), 'sanitizers': sanitize,
            'allocation-RCU-and-element-ownership-boundaries': 'explicit synthetic fixtures',
            'Linux-RCU-qualified': False, 'concurrent-packet-path-qualified': False,
            'module-loaded': False, 'full-fw4-qualified': False, 'hardware-accessed': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, required=True); p.add_argument('--out', type=Path, required=True)
    p.add_argument('--no-sanitize', action='store_true'); a = p.parse_args()
    if a.out.exists(): raise ValueError('preserve existing lifecycle evidence')
    result = check(a.source, not a.no_sanitize)
    a.out.write_text(json.dumps(result, indent=2)+'\n')
    print('PASS 4096 actual lifecycle cases and six unsafe controls; bounded fixture only')
