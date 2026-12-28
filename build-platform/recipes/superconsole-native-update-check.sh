#!/bin/bash
# Real package transactions against a preserved image; no compilation or device.
set -euo pipefail
A="$SCBUILD_ARTIFACTS"
SDK=$(find /work/sdk -mindepth 1 -maxdepth 1 -type d -name 'openwrt-sdk-*')
APK="$SDK/staging_dir/host/bin/apk"
TOOLS=/work/recipe/src
M="$TOOLS/$SC_UPDATE_MANIFEST"
"$SDK/staging_dir/host/bin/unsquashfs4" -q -n -no-xattrs -d /work/root /work/baseline/rootfs.squashfs etc lib usr bin sbin www > "$A/extract.log" 2>&1
mkdir -p /work/packages /work/rollback
tar --zstd -xf /work/baseline-packages/packages.tar.zst -C /work/packages
python3 -I - "$M" "$TOOLS" "${SC_PRIME_UPDATE_MANIFEST:-}" "$APK" "$A" <<'PY'
import hashlib,json,runpy,shutil,subprocess,sys
from pathlib import Path
m=json.load(open(sys.argv[1]))
for f,k in [('/work/baseline/rootfs.squashfs','rootfs-sha256'),('/work/baseline-packages/packages.tar.zst','packages-sha256')]:
    assert hashlib.sha256(Path(f).read_bytes()).hexdigest()==m['baseline'][k],f
# Reproduce an already-admitted application update before testing the next
# incremental pair. This remains an offline native APK transaction with scripts
# disabled; no installed-device state, trust or service is modified.
if sys.argv[3]:
    prime=json.load(open(Path(sys.argv[2])/sys.argv[3]))
    assert prime['baseline']==m['baseline'], 'priming image differs'
    versions=runpy.run_path(str(Path(sys.argv[2])/'product/superconsole/packages/tests/native_update.py'))['versions']
    root=Path('/work/root'); initial=versions(root); wanted=dict(initial); apks=[]
    for p in prime['packages']:
        before=p['before']; assert initial.get(p['name'])==(before['version'] if before else None)
        e=p['after']; path=Path('/work/updates')/e['file']
        assert hashlib.sha256(path.read_bytes()).hexdigest()==e['sha256'], path.name
        wanted[p['name']]=e['version']; apks.append(str(path))
    result=subprocess.run([sys.argv[4],'--root',str(root),'--usermode','--arch',m['architecture'],
        '--allow-untrusted','--no-network','--no-cache','--no-scripts','--repositories-file','/dev/null','add']+apks,
        text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (Path(sys.argv[5])/'native-prime.log').write_text(result.stdout)
    assert result.returncode==0, result.stdout
    assert versions(root)==wanted, 'primed package state differs'
for p in m['packages']:
    e=p['before']
    if e is None: continue
    matches=list(Path('/work/packages').rglob(e['file']))+list(Path('/work/updates').glob(e['file']))
    matches=[p for p in matches if hashlib.sha256(p.read_bytes()).hexdigest()==e['sha256']]
    assert len(matches)==1,e['file']
    assert hashlib.sha256(matches[0].read_bytes()).hexdigest()==e['sha256'],e['file']
    shutil.copyfile(matches[0],Path('/work/rollback')/e['file'])
PY
check=()
[ -z "${SC_POST_UPGRADE_CHECK:-}" ] || check=(--post-upgrade-check "$TOOLS/$SC_POST_UPGRADE_CHECK")
python3 -I "$TOOLS/product/superconsole/packages/tests/native_update.py" \
  --apk "$APK" --root /work/root --manifest "$M" --updates /work/updates \
  --rollback /work/rollback --output "$A/native-update.json" "${check[@]}"
cp "$M" "$A/product-update.json"
"$APK" --version > "$A/apk-version.txt"
printf '%s\n' 'Offline native APK transactions and selected synthetic program checks; no package rebuild, device access, package maintainer scripts, live trust change or deployment.' > "$A/BUILD-STATUS.txt"
