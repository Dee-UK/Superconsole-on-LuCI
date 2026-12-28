#!/usr/bin/env python3
"""Mechanical architecture compliance checks (AGENTS.md rules 1, 2, 5, 6, 9, 11, 14).

Run from anywhere: python3 -I tools/check-architecture.py
Exit status 1 on any finding. Checks are deliberately simple and conservative; a
finding is fixed or justified by an ADR, never silenced by widening a pattern.
"""
import hashlib
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Rule 1/2: device-independent product code. Applies to these trees once they exist.
COMMON_TREES = ["product/superconsole/ui", "product/superconsole/core", "product/superconsole/api"]
DEVICE_LITERAL = re.compile(r"(?i)\b(y5(-210mu)?|e5(-250ma)?|er701|mc7510|ukl|greenpacket|zte)\b")
RAW_MODEM = re.compile(r"(?i)(\bAT[+^$%][A-Z]|\bMIPC_[A-Z0-9_]+|/dev/(ttyC|ccci|ttyUSB|cdc-wdm|ccmni|wwan))")
UI_TREE = "product/superconsole/ui"
CORE_TREE = "product/superconsole/core"

# Rule 5/9: build definitions must not depend on mutable host paths.
HOST_PATH = re.compile(r"(/Users/|/private/tmp/|\.lima-y5/|\.e5-build-20261121/|/home/[a-z]+/)")

# Rule 14: content that never belongs in Git.
FORBIDDEN_SUFFIX = {".apk", ".ipk", ".img", ".bin", ".ubi", ".squashfs", ".cpio", ".ko", ".o", ".a",
                    ".so", ".dylib", ".pem", ".key", ".p12", ".tar", ".tgz", ".zst", ".gz", ".xz"}
MAX_BYTES = 1_000_000

findings = []


def tracked():
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-co", "--exclude-standard"],
                         capture_output=True, text=True, check=True).stdout
    return [ROOT / p for p in out.splitlines() if (ROOT / p).is_file()]


def rel(p):
    return str(p.relative_to(ROOT))


def check_common_code(files):
    for f in files:
        r = rel(f)
        if not any(r.startswith(t + "/") for t in COMMON_TREES) or r.endswith(".md"):
            continue
        text = f.read_text(errors="ignore")
        for n, line in enumerate(text.splitlines(), 1):
            if DEVICE_LITERAL.search(line):
                findings.append("%s:%d device literal in common product code: %s" % (r, n, line.strip()[:100]))
            if r.startswith((UI_TREE + "/", CORE_TREE + "/")) and RAW_MODEM.search(line):
                findings.append("%s:%d raw modem/device access outside the radio engine (ADR-0011)" % (r, n))


def check_profiles():
    dirs = [ROOT / "devices", ROOT / "product" / "superconsole" / "packages", ROOT / "distribution" / "openwrt"]
    for f in sorted(x for d in dirs if d.is_dir() for x in d.glob("*/*.toml")):
        if f.stem != f.parent.name:
            continue
        data = tomllib.loads(f.read_text())
        if data.get("deployment", {}).get("authorised") is not False:
            findings.append("%s: deployment.authorised must be false" % rel(f))
        if HOST_PATH.search(f.read_text()):
            findings.append("%s: host-specific path in device profile" % rel(f))


def check_recipes():
    for f in sorted((ROOT / "build-platform" / "recipes").glob("*")):
        for n, line in enumerate(f.read_text(errors="ignore").splitlines(), 1):
            if HOST_PATH.search(line):
                findings.append("%s:%d host-specific path in build recipe" % (rel(f), n))


def check_content(files):
    for f in files:
        r = rel(f)
        if f.suffix.lower() in FORBIDDEN_SUFFIX:
            findings.append("%s: forbidden artifact type in Git" % r)
        if f.stat().st_size > MAX_BYTES:
            findings.append("%s: larger than %d bytes" % (r, MAX_BYTES))
        head = f.read_bytes()[:8192]
        if b"\0" in head:
            findings.append("%s: binary content" % r)


def moved_to(path, moves):
    seen = set()
    while path is not None and path in moves and path not in seen:
        seen.add(path)
        path = moves[path]
    return path


def check_provenance():
    mf = ROOT / "provenance" / "MOVES.json"
    moves = {m["from"]: m["to"] for m in json.loads(mf.read_text())["moves"]} if mf.exists() else {}
    for m in (json.loads(mf.read_text())["moves"] if mf.exists() else []):
        if m["to"] is None and not re.fullmatch(r"ADR-\d{4}", m.get("adr", "")):
            findings.append("provenance/MOVES.json: removal of %s needs an adr reference" % m["from"])
    for m in sorted((ROOT / "provenance").glob("IMP-*.json")):
        doc = json.loads(m.read_text())
        for k in ("source_repository", "source_commit", "files"):
            if k not in doc:
                findings.append("%s: missing %s" % (rel(m), k))
        if not re.fullmatch(r"[0-9a-f]{40}", doc.get("source_commit", "")):
            findings.append("%s: source_commit must be a full commit id" % rel(m))
        for e in doc.get("files", []):
            dest = moved_to(e["dest_path"], moves)
            if dest is None:
                continue  # removal recorded in MOVES.json with its ADR
            if not (ROOT / dest).exists():
                findings.append("%s: imported file %s no longer present (record removal in an ADR)"
                                % (rel(m), e["dest_path"]))


def check_architecture_docs():
    # The governing documents are pinned: edits go through an ADR and a new import.
    m = ROOT / "provenance" / "IMP-0001-build-platform.json"
    if not m.exists():
        return
    for e in json.loads(m.read_text())["files"]:
        if e["dest_path"].startswith("docs/architecture/"):
            got = hashlib.sha256((ROOT / e["dest_path"]).read_bytes()).hexdigest()
            if got != e["sha256"]:
                findings.append("%s: governing document changed without a new pinned import" % e["dest_path"])


def check_adrs():
    for f in sorted((ROOT / "docs" / "adr").glob("ADR-*.md")):
        t = f.read_text()
        for field in ("Status:", "Owner:", "Evidence", "Decision"):
            if field not in t:
                findings.append("%s: ADR lacks %r" % (rel(f), field))


def check_schemas():
    for f in sorted((ROOT / "product").rglob("*.schema.json")):
        try:
            d = json.loads(f.read_text())
        except ValueError as e:
            findings.append("%s: invalid JSON (%s)" % (rel(f), e))
            continue
        if not re.search(r"/v\d+/", d.get("$id", "")):
            findings.append("%s: $id must carry a contract major version" % rel(f))


def main():
    files = tracked()
    check_common_code(files)
    check_profiles()
    check_recipes()
    check_content(files)
    check_provenance()
    check_architecture_docs()
    check_adrs()
    check_schemas()
    for x in findings:
        print("FINDING", x)
    print("%d files checked, %d findings" % (len(files), len(findings)))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
