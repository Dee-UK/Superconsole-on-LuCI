#!/usr/bin/env python3
"""Restore private inputs that stay out of Git, from the NAS CAS, and verify every file.

    python3 -I tools/restore-private-inputs.py radio-engine

Reads the named lock file, streams the CAS object over ssh, checks the object hash,
extracts only the listed paths and checks each file's SHA-256. Never overwrites a file
whose content differs from the lock; reports it instead.
"""
import hashlib, io, json, os, shlex, subprocess, sys, tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCKS = {"radio-engine": ROOT / "product/superconsole/radio/PRIVATE-INPUTS.lock.json"}
NAS_HOST = os.getenv("SCBUILD_NAS_HOST", "sc-archive")
NAS_ROOT = os.getenv("SCBUILD_NAS_ROOT", "/srv/superconsole")


def main(name):
    lock = json.loads(LOCKS[name].read_text())
    sha = lock["cas_sha256"]
    want = lock["files"]
    todo = {p: h for p, h in want.items()
            if not ((ROOT / p).exists() and hashlib.sha256((ROOT / p).read_bytes()).hexdigest() == h)}
    for p in todo:
        if (ROOT / p).exists():
            raise SystemExit("%s exists with different content; not overwriting" % p)
    if not todo:
        print("all %d files present and verified" % len(want))
        return 0
    obj = "%s/cas/sha256/%s/%s" % (NAS_ROOT, sha[:2], sha)
    data = subprocess.run(["ssh", "-o", "BatchMode=yes", "--", NAS_HOST, "cat " + shlex.quote(obj)], capture_output=True, check=True).stdout
    if hashlib.sha256(data).hexdigest() != sha:
        raise SystemExit("CAS object hash mismatch")
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        for m in t.getmembers():
            if m.name in todo and m.isfile():
                b = t.extractfile(m).read()
                if hashlib.sha256(b).hexdigest() != todo[m.name]:
                    raise SystemExit("%s: hash mismatch inside CAS object" % m.name)
                dest = ROOT / m.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b)
                dest.chmod(m.mode & 0o755 | 0o600)
                del todo[m.name]
    if todo:
        raise SystemExit("missing from CAS object: %s" % ", ".join(sorted(todo)))
    print("restored and verified %d files" % len(want))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "radio-engine"))
