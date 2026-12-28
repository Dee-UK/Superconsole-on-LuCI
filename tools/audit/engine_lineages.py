#!/usr/bin/env python3
"""Three-way classification of the heritage radio engine across lineages (read-only).

Base B  = merge-base(main, Y5 lineage)       (2026-11-01)
Base BE = merge-base(Y5, E5) inside the Y5/E5 lineage (2026-11-13)
Heads: Y (claude/y5-connectivity), E (codex/mt6890-e5-reconcile), M (main).
Prints JSON: per path the blob at each ref and a classification.
"""
import json, subprocess, sys
repo = sys.argv[1]
REFS = {"Y": "claude/y5-connectivity", "E": "codex/mt6890-e5-reconcile", "M": "main"}
PREFIX = "device/radio"

def git(*a):
    return subprocess.run(["git", "-C", repo] + list(a), capture_output=True, text=True, check=True).stdout

def tree(ref):
    out = {}
    for line in git("ls-tree", "-r", ref, PREFIX).splitlines():
        meta, path = line.split("\t", 1)
        out[path] = meta.split()[2]
    return out

B = git("merge-base", REFS["M"], REFS["Y"]).strip()
BE = git("merge-base", REFS["Y"], REFS["E"]).strip()
t = {"B": tree(B), "BE": tree(BE)}
t.update({k: tree(v) for k, v in REFS.items()})
paths = sorted(set().union(*[set(x) for x in t.values()]))
rows, counts = [], {}
for p in paths:
    b, be, y, e, m = (t[k].get(p) for k in ("B", "BE", "Y", "E", "M"))
    # Y5/E5 lineage result: 3-way between Y and E over BE
    if y == e:
        ye, ye_src = y, "Y=E"
    elif y == be:
        ye, ye_src = e, "E-only"
    elif e == be:
        ye, ye_src = y, "Y-only"
    else:
        ye, ye_src = None, "Y/E conflict"
    # cross-lineage: 3-way between (Y/E result) and M over B
    if ye_src == "Y/E conflict":
        cls = "conflict:Y/E"
    elif ye == m:
        cls = "common" if ye == b else "same-change"
    elif ye == b:
        cls = "M-only" if m is not None else "deleted-in-M"
    elif m == b:
        cls = "YE-only(%s)" % ye_src if ye is not None else "deleted-in-YE"
    else:
        cls = "conflict:YE/M"
    counts[cls.split("(")[0]] = counts.get(cls.split("(")[0], 0) + 1
    rows.append({"path": p, "class": cls, "B": b, "BE": be, "Y": y, "E": e, "M": m})
json.dump({"base_B": B, "base_BE": BE, "refs": {k: git("rev-parse", v).strip() for k, v in REFS.items()},
           "counts": counts, "files": rows}, sys.stdout, indent=1)
print()
