#!/usr/bin/env python3
"""Git merge driver for build-platform/catalogue.json: union of entries by id.

Both sides normally only add CAS entries, which a line merge reports as a conflict because
the file is one sorted JSON document. Entries present on one side are kept; an id whose
entry differs between the sides is a real conflict and the merge stops (exit 1).
Registered in .gitattributes; enable once per clone:
  git config merge.catalogue-union.driver "python3 tools/merge-catalogue.py %O %A %B"
"""
import json
import sys
from pathlib import Path


def main(base, ours, theirs):
    a = json.loads(Path(ours).read_text())
    b = json.loads(Path(theirs).read_text())
    ea = {e['id']: e for e in a['entries']}
    eb = {e['id']: e for e in b['entries']}
    clash = sorted(i for i in ea if i in eb and ea[i] != eb[i])
    if clash:
        print('catalogue.json: entries differ on both sides: %s' % ', '.join(clash), file=sys.stderr)
        return 1
    merged = dict(b)
    merged.update({k: v for k, v in a.items() if k != 'entries'})
    merged['entries'] = sorted({**eb, **ea}.values(), key=lambda e: e['id'])
    Path(ours).write_text(json.dumps(merged, indent=2, sort_keys=True) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:4]))
