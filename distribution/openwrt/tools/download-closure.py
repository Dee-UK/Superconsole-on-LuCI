#!/usr/bin/env python3
"""Package directories whose sources a configuration needs: the selected packages and
the transitive build/host dependency closure, evaluated from OpenWrt's own metadata
(tmp/.packagedeps) against the effective .config. Prints "dir<TAB>package" per line,
where package is one selectable package built from that dir (empty if none), so the
download configuration can select it and one native `make download` covers the dir."""
import re
import sys
from pathlib import Path

tree = Path(sys.argv[1])
cfg = {m[1] for m in re.finditer(r'^CONFIG_(\S+)=[ym]$', (tree / '.config').read_text(), re.M)}
deps, selected, owner = {}, set(), {}
IF = re.compile(r'\$\(if \$\(CONFIG_([^)]+)\),([^()]*)\)')
for line in (tree / 'tmp/.packagedeps').read_text().splitlines():
    m = re.match(r'package-\$\(CONFIG_PACKAGE_(\S+)\) \+= (\S+)$', line)
    if m:
        owner.setdefault(m[2], m[1])
        if 'PACKAGE_' + m[1] in cfg:
            selected.add(m[2])
        continue
    m = re.match(r'\$\(curdir\)/(\S+?)(?:/host)?/compile \+= (.*)$', line)
    if not m:
        continue
    rhs = IF.sub(lambda c: c[2] if c[1] in cfg else '', m[2])
    rhs = re.sub(r'\$\([^)]*\)', lambda t: t[0] if t[0] == '$(curdir)' else '', rhs)
    for d in re.findall(r'\$\(curdir\)/(\S+?)(?:/host)?/compile', rhs):
        deps.setdefault(m[1], set()).add(d)
seen, todo = set(), list(selected)
while todo:
    d = todo.pop()
    if d not in seen:
        seen.add(d)
        todo.extend(deps.get(d, ()))
print('\n'.join(f'{d}\t{owner.get(d, "")}' for d in sorted(seen)))
