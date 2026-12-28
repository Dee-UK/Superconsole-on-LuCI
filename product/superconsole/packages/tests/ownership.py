#!/usr/bin/env python3
"""Build-time file-ownership check over `apk adbdump` outputs (design 08 §4).

apk-tools 3.0.9 reports an overwrite error at install time but still registers the
offending package (observed 26 Nov 2026), so ownership collisions must be refused
before publication. Two packages may own the same file only when both provide the
same exclusive slot (e.g. superconsole-device-slot=1), so apk can never install both.

    python3 -I ownership.py DUMP_DIR      # one <package>.txt adbdump per package
"""
import collections
import re
import sys
from pathlib import Path

EXCLUSIVE = re.compile(r"^(superconsole-device-slot)=")


def parse(text):
    name, provides, files = None, [], []
    section, cur_dir, in_files = None, None, False
    for line in text.splitlines():
        if re.match(r"^\S", line):
            section = line.split(":")[0]
            in_files = False
            continue
        m = re.match(r"^\s+name: (.+)$", line)
        if section == "info" and m and name is None:
            name = m.group(1).strip()
        if section == "info":
            pm = re.match(r"^\s+provides: # \d+ items?$", line)
            if pm:
                section = "info-provides"
                continue
        if section == "info-provides":
            im = re.match(r"^\s+- (.+)$", line)
            if im:
                provides.append(im.group(1).strip())
                continue
            section = "info"
        if section == "paths":
            dm = re.match(r"^  - name: (.+)$", line)
            if dm:
                cur_dir, in_files = dm.group(1).strip(), False
                continue
            if re.match(r"^\s+files: # \d+ items?$", line):
                in_files = True
                continue
            fm = re.match(r"^\s+- name: (.+)$", line)
            if in_files and fm and cur_dir is not None:
                files.append(cur_dir + "/" + fm.group(1).strip())
    return name, provides, files


def main():
    owners = collections.defaultdict(set)   # versions of one package never collide
    slots = {}
    for f in sorted(Path(sys.argv[1]).glob("*.txt")):
        name, provides, files = parse(f.read_text())
        if not name:
            print("ERROR unparsable dump", f)
            return 2
        slots.setdefault(name, set()).update(p.split("=")[0] for p in provides if EXCLUSIVE.match(p))
        for path in files:
            owners[path].add(name)
    bad = 0
    for path, pkgs in sorted(owners.items()):
        if len(pkgs) < 2:
            continue
        shared = set.intersection(*(slots[p] for p in pkgs))
        if shared:
            continue
        bad += 1
        print("COLLISION %s owned by %s" % (path, ", ".join(sorted(pkgs))))
    print("%d paths, %d collisions" % (len(owners), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
