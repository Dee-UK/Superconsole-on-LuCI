#!/usr/bin/env python3
"""Publication safety scan over every commit reachable from HEAD (not just the tree).

Run before creating or pushing to any remote: python3 -I tools/check-publication.py
Finds private keys, tokens, public IPv4 addresses, e-mail addresses, MAC addresses,
IMEI/ICCID-like numbers and binary blobs in history. Exit status 1 on any finding.
"""
import argparse
import hashlib
import ipaddress
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATTERNS = {
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "token": re.compile(r"\b(ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16})\b"),
    "e-mail": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "MAC address": re.compile(r"\b[0-9a-fA-F]{2}(:[0-9a-fA-F]{2}){5}\b"),
    "IMEI/ICCID-like": re.compile(r"\b(\d{15}|89\d{17,18})\b"),
}
IPV4 = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")
# Attribution trailers are expected; nothing else in history may carry an address.
ALLOWED_EMAIL = {"noreply@anthropic.com"}
# RFC 2606 / 6761 reserved names can never identify a real person or host.
RESERVED_DOMAIN = re.compile(r"@([A-Za-z0-9.-]+\.)?(invalid|example|test|localhost)$", re.I)


def git(*a):
    return subprocess.run(["git", "-C", str(ROOT)] + list(a), capture_output=True, check=True).stdout


def blob_contents(objects):
    """Read the selected closure once, without a Git subprocess per object.

    This changes transport only: no cache, path exclusion or additional ref is
    introduced. Consume non-blob bodies too so the next response stays framed.
    Missing, truncated or malformed responses fail the publication check closed.
    """
    command = ["git", "-C", str(ROOT), "cat-file", "--batch"]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        for sha, path in objects:
            process.stdin.write((sha + "\n").encode())
            process.stdin.flush()
            header = process.stdout.readline().split()
            if len(header) != 3 or header[0] != sha.encode():
                raise ValueError("Git object unavailable or response differs: " + sha)
            size = int(header[2])
            if size < 0:
                raise ValueError("negative Git object size")
            data = process.stdout.read(size)
            if len(data) != size or process.stdout.read(1) != b"\n":
                raise ValueError("truncated Git object: " + sha)
            if header[1] == b"blob":
                yield sha, path, data
        process.stdin.close()
        if process.wait() != 0:
            raise subprocess.CalledProcessError(process.returncode, command)
    finally:
        if not process.stdin.closed:
            process.stdin.close()
        if process.poll() is None:
            process.terminate()
        process.wait()
        process.stdout.close()


def exceptions():
    import json
    f = ROOT / "tools" / "publication-exceptions.json"
    if not f.exists():
        return set()
    return {(e["blob"], e["kind"], e["value_sha256"]) for e in json.loads(f.read_text())["exceptions"]}


def main(revisions=None, all_refs=False):
    revisions = revisions or ["HEAD"]
    for revision in revisions:
        if revision != "HEAD" and not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", revision):
            raise ValueError("expected a full object ID")
        # References without commit ancestry are refused rather than silently omitted.
        git("rev-parse", "--verify", revision + "^{commit}")
    scope = ["--all"] if all_refs else revisions
    findings = []
    allowed = exceptions()
    blobs = set()
    for line in git("rev-list", "--objects", *scope).decode().splitlines():
        parts = line.split(" ", 1)
        if len(parts) == 2:
            blobs.add((parts[0], parts[1]))
    for sha, path, data in blob_contents(sorted(blobs, key=lambda x: x[1])):
        if b"\0" in data[:8192]:
            findings.append("%s: binary blob %s" % (path, sha[:12]))
            continue
        text = data.decode(errors="ignore")
        for name, pat in PATTERNS.items():
            for m in pat.finditer(text):
                if name == "e-mail" and (m.group(0) in ALLOWED_EMAIL or RESERVED_DOMAIN.search(m.group(0))):
                    continue
                key = (sha, name, hashlib.sha256(m.group(0).encode()).hexdigest())
                if key in allowed:
                    continue
                findings.append("%s: %s %r" % (path, name, m.group(0)[:40]))
        for m in IPV4.finditer(text):
            try:
                ip = ipaddress.IPv4Address(m.group(1))
            except ValueError:
                continue
            key = (sha, "public IPv4", hashlib.sha256(str(ip).encode()).hexdigest())
            if ip.is_global and key not in allowed:
                findings.append("%s: public IPv4 %s" % (path, ip))
    # Check both raw identities. A mailmap cannot anonymise a Git object.
    identities = git("log", "--format=%H%x00%ae%x00%ce", *scope).decode(errors="replace")
    for line in identities.splitlines():
        commit, author, committer = line.split("\0")
        for role, email in (("author", author), ("committer", committer)):
            if (email in ALLOWED_EMAIL or RESERVED_DOMAIN.search(email)
                    or re.fullmatch(r"(?:[0-9]+\+)?[A-Za-z0-9-]+@users\.noreply\.github\.com", email)
                    or email == "noreply" + "@github.com"):
                continue
            findings.append("%s: use a private %s address" % (commit[:12], role))
    msgs = git("log", "--format=%H%n%an <%ae>%n%B", *scope).decode(errors="ignore")
    for m in PATTERNS["private key"].finditer(msgs):
        findings.append("commit message: private key")
    for x in sorted(set(findings)):
        print("FINDING", x)
    print("%d blobs scanned, %d findings" % (len(blobs), len(set(findings))))
    return 1 if findings else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", action="append", help="full object ID to scan with all of its history; repeat for multiple refs")
    parser.add_argument("--all-refs", action="store_true", help="explicit repository-wide audit including unrelated local refs")
    args = parser.parse_args()
    if args.all_refs and args.revision:
        parser.error("select either explicit revisions or all refs")
    sys.exit(main(args.revision, args.all_refs))
