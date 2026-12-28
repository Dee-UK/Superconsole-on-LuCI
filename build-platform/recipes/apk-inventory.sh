#!/bin/bash
# Inventory one private APK with the pinned SDK's native apk tool: metadata, every file
# with mode, owner and SHA-256. Read-only evidence; the APK is not installed anywhere.
set -euo pipefail
A="$SCBUILD_ARTIFACTS"
SDK=$(find /work/sdk -mindepth 1 -maxdepth 1 -type d -name 'openwrt-sdk-*')
APK="$SDK/staging_dir/host/bin/apk"
IN=$(ls /work/input/*.apk)
"$APK" adbdump "$IN" > "$A/adbdump.txt"
mkdir -p /work/x
"$APK" extract --allow-untrusted --destination /work/x "$IN" > "$A/extract.log" 2>&1 || "$APK" extract --allow-untrusted --destination /work/x --no-chown "$IN" >> "$A/extract.log" 2>&1
python3 - /work/x "$A/inventory.json" <<'PY'
import hashlib, json, os, stat, sys
root, out = sys.argv[1:]
rows = []
for d, dirs, files in os.walk(root):
    for n in sorted(dirs + files):
        p = os.path.join(d, n); st = os.lstat(p); rel = os.path.relpath(p, root)
        row = {'path': rel, 'mode': oct(stat.S_IMODE(st.st_mode)), 'type': 'dir' if stat.S_ISDIR(st.st_mode) else 'link' if stat.S_ISLNK(st.st_mode) else 'file'}
        if row['type'] == 'file':
            row['sha256'] = hashlib.sha256(open(p, 'rb').read()).hexdigest(); row['size'] = st.st_size
            with open(p, 'rb') as f: head = f.read(64)
            row['elf'] = head[:4] == b'\x7fELF'
        if row['type'] == 'link': row['target'] = os.readlink(p)
        rows.append(row)
json.dump(sorted(rows, key=lambda r: r['path']), open(out, 'w'), indent=1)
print(len(rows), 'entries')
PY
file -b $(find /work/x -type f -perm -u+x | sort | head -60) | sort | uniq -c > "$A/elf-kinds.txt" || true
printf '%s\n' 'APK inventory only; nothing installed; private' > "$A/BUILD-STATUS.txt"
