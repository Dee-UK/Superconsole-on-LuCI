#!/usr/bin/env python3
"""Measure SuperConsole product divergence across heritage Git refs (read-only).

Reads committed trees with `git archive` into a temporary directory; never touches
worktrees, devices or the build VM. Output is JSON on stdout, used by
docs/audit/03-DIVERGENCE-REGISTER.md.

    python3 -I tools/audit/divergence.py "<heritage repo>" > docs/audit/data/divergence-measurements.json
"""
import collections
import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile

# Reference identities. Each is the newest committed state of that device line found in
# the audit; it is not a claim that the commit is what is installed on the device.
REFS = {
    "y5": "claude/y5-connectivity",          # Y5 r43 record (Y5/E5 lineage)
    "e5": "codex/mt6890-e5-reconcile",       # E5 persistent94 record (Y5/E5 lineage)
    "main": "main",                          # MC7510/ER701 lineage
}

PKG = "packages/luci-app-superconsole"
UI_SETS = {
    "y5": [PKG, "device/y5-native-ui", "device/y5-unified-ui"],
    "e5": [PKG, "device/y5-native-ui", "device/ow25-wifi-ui"],
    "mc7510": ["device/mc7510-superconsole25"],
    "er701": ["device/er701-radio", "device/er701-controls", "device/er701-overview", "device/er701-sms",
              "device/er701-telephony", "device/er701-network-status", "device/er701-cellular-status",
              "device/er701-passthrough", "device/er701-boot-control", "device/er701-administration"],
}
UI_REF = {"y5": "y5", "e5": "e5", "mc7510": "main", "er701": "main"}
RPC_RE = re.compile(r"object:\s*['\"]([\w.\-]+)['\"]\s*,\s*method:\s*['\"]([\w.\-]+)['\"]", re.S)
LITERAL_RE = re.compile(r"\b(Y5|E5|MC7510|ER701|mc7510|er701)\b|y5-|e5-")
OWRT_CORE = {"file", "luci", "luci-rpc", "network.interface", "service", "session", "system", "uci", "rc", "log",
             "luci.pbr"}


def run(*a, cwd=None):
    return subprocess.run(a, cwd=cwd, capture_output=True, check=True).stdout


def export(repo, ref, dest):
    data = run("git", "-C", repo, "archive", ref)
    path = os.path.join(dest, "a.tar")
    with open(path, "wb") as f:
        f.write(data)
    with tarfile.open(path) as t:
        t.extractall(dest, filter="data")
    os.unlink(path)


def tree(root, sub):
    out = {}
    base = os.path.join(root, sub)
    for d, _, fs in os.walk(base):
        for f in fs:
            full = os.path.join(d, f)
            with open(full, "rb") as fh:
                out[os.path.relpath(full, base)] = hashlib.sha256(fh.read()).hexdigest()
    return out


def compare(a, b):
    ka, kb = set(a), set(b)
    shared = ka & kb
    same = sum(1 for k in shared if a[k] == b[k])
    return {"files_a": len(a), "files_b": len(b), "shared_paths": len(shared), "identical": same,
            "differ": len(shared) - same, "only_a": len(ka - kb), "only_b": len(kb - ka),
            "content_overlap": len(set(a.values()) & set(b.values())),
            "differing_paths": sorted(k for k in shared if a[k] != b[k])}


def ui_scan(root, dirs):
    rpc = collections.defaultdict(set)
    literals = collections.Counter()
    js = 0
    for sub in dirs:
        for d, _, fs in os.walk(os.path.join(root, sub)):
            for f in fs:
                if not f.endswith(".js"):
                    continue
                js += 1
                with open(os.path.join(d, f), errors="ignore") as fh:
                    t = fh.read()
                for o, m in RPC_RE.findall(t):
                    rpc[o].add(m)
                literals[os.path.join(sub, os.path.relpath(os.path.join(d, f), os.path.join(root, sub)))] += \
                    len(LITERAL_RE.findall(t))
    product = {o: sorted(m) for o, m in rpc.items() if o not in OWRT_CORE}
    return {"js_files": js, "rpc_objects": {o: sorted(m) for o, m in sorted(rpc.items())},
            "product_methods": sorted("%s.%s" % (o, m) for o, ms in product.items() for m in ms),
            "files_with_device_literals": sum(1 for v in literals.values() if v),
            "device_literal_hits": sum(literals.values())}


def main():
    repo = sys.argv[1]
    commits = {k: run("git", "-C", repo, "rev-parse", r).decode().strip() for k, r in REFS.items()}
    with tempfile.TemporaryDirectory() as tmp:
        roots = {}
        for k, r in REFS.items():
            roots[k] = os.path.join(tmp, k)
            os.makedirs(roots[k])
            export(repo, r, roots[k])
        pkg = {k: tree(roots[k], PKG) for k in REFS}
        mc = tree(roots["main"], "device/mc7510-superconsole25")
        result = {
            "schema": 1, "refs": REFS, "commits": commits,
            "package": {"y5_vs_e5": compare(pkg["y5"], pkg["e5"]),
                        "y5_vs_main": compare(pkg["y5"], pkg["main"]),
                        "y5_vs_mc7510_sc25": compare(pkg["y5"], mc)},
            "radio_engine": {"y5_vs_main": compare(tree(roots["y5"], "device/radio"), tree(roots["main"], "device/radio")),
                             "e5_vs_main": compare(tree(roots["e5"], "device/radio"), tree(roots["main"], "device/radio"))},
            "ui": {dev: ui_scan(roots[UI_REF[dev]], dirs) for dev, dirs in UI_SETS.items()},
        }
        sets = {d: set(v["product_methods"]) for d, v in result["ui"].items()}
        result["rpc_overlap"] = {"%s_%s" % (a, b): {"shared": sorted(sets[a] & sets[b]),
                                                    "union": len(sets[a] | sets[b])}
                                 for a in sets for b in sets if a < b}
        for v in result["package"].values():
            if len(v["differing_paths"]) > 60:
                v["differing_paths"] = v["differing_paths"][:60] + ["..."]
        for v in result["radio_engine"].values():
            v["differing_paths"] = v["differing_paths"][:80]
    json.dump(result, sys.stdout, indent=1, sort_keys=True)
    print()


if __name__ == "__main__":
    main()
