#!/bin/bash
# Private ER701 development pair. The default job replays the December trial.
# No release admission, qualification claim, signing key or device access.
set -euo pipefail
umask 077
P=/work/product/src
D="$P/distribution/openwrt"
K=/work/kernel/cohort
B="$P/devices/er701/image.toml"
A="$SCBUILD_ARTIFACTS"
ROOT=/work/root/rootfs.squashfs
test "$(id -u)" != 0
# Use the same selection as the distribution and signer.
selection=$(python3 -I - "$P" "$B" <<'SELECT'
import json, re, sys, tomllib
from pathlib import Path
p, board = map(Path, sys.argv[1:])
c = tomllib.loads(board.read_text())
profile = tomllib.loads(board.with_name('distribution.toml').read_text())
manifest = profile['kernel_cohort_manifest']
if not re.fullmatch(r'platform/kernel/mt6990/cohorts/[\w.-]+\.json', manifest):
    sys.exit('Unexpected cohort path')
k = json.loads((p/manifest).read_text())
boot, root = c['boot'], c['root']
if (c['schema'] != 1 or c['device'] != 'er701' or profile['target'] != 'mt6990' or
        profile['image_contract'] != str(board.relative_to(p)) or
        boot['header']['board'] != profile['target'] or root['medium'] != 'emmc-gpt' or
        k['profile']['device'] != c['device'] or k['profile']['soc'] != profile['target'] or
        k['cohort-id'] != profile['kernel_cohort']):
    sys.exit('ER701 board and kernel profile mismatch')
if boot['partition'] not in ('boot_a', 'boot_b') or root['partition'] != 'rootfs_' + boot['partition'][-1]:
    sys.exit('Inconsistent boot and root slots')
print(manifest, boot['partition'], root['partition'])
SELECT
)
read -r manifest boot root <<< "$selection"
[[ $SC_TRIAL_DT_SHA256 =~ ^[0-9a-f]{64}$ ]]
echo "$SC_TRIAL_DT_SHA256  /work/board/kernel-native-board.dtimg" | sha256sum -c -
ln -s "$K/Image.gz" /work/board/Image.gz
python3 -I "$P/platform/kernel/common/tools/verify-artifacts.py" \
  "$P/$manifest" "$K" > "$A/kernel-cohort-verify.json"

# Same packer and pad-rootfs command as the common LK/eMMC image definition.
python3 -I "$D/targets/common/android_bootimg_v2.py" pack --contract "$B" \
  --kernel "$K/Image.gz" --dtb /work/board/kernel-native-board.dtimg --output "$A/$boot-unsigned.img"
if [[ -v SC_TRIAL_BOOT_SHA256 ]]; then
  [[ $SC_TRIAL_BOOT_SHA256 =~ ^[0-9a-f]{64}$ ]]
  echo "$SC_TRIAL_BOOT_SHA256  $A/$boot-unsigned.img" | sha256sum -c -
fi
tar -C /work --zstd --no-same-owner -xf /work/stage/toolchain-stage.tar.zst staging_dir/host
H=/work/staging_dir/host/bin
cp "$ROOT" "$A/$root.img"
"$H/padjffs2" "$A/$root.img" 64
"$H/unsquashfs4" -q -n -no-xattrs -d /work/rootfs "$ROOT" etc lib usr bin sbin www

python3 -I "$P/platform/kernel/common/tools/verify-regdb.py" \
  --manifest "$P/$manifest" --artifacts "$K" \
  --database /work/rootfs/lib/firmware/regulatory.db --signature /work/rootfs/lib/firmware/regulatory.db.p7s \
  --output "$A/regdb.json"

# Reuse the common assembled-image checks on the independently archived board
# stage and distribution. Neither input manifest is rewritten or promoted.
python3 -I - "$P" "$A" "$B" "$ROOT" <<'PY'
import json, runpy, sys, tomllib
from pathlib import Path
p, out, contract, root = map(Path, sys.argv[1:])
tools = p/'distribution/openwrt/tools'
image = runpy.run_path(str(tools/'check-firmware-image.py'))
installed = runpy.run_path(str(tools/'image-manifest.py'))['installed']
c = tomllib.loads(contract.read_text())
tree = Path('/work/rootfs')
m = json.loads(root.with_name('image-manifest.json').read_text())
k = m['kernel_cohort']
sha = image['sha']
profile = tomllib.loads(contract.with_name('distribution.toml').read_text())
cohort = json.loads((p/profile['kernel_cohort_manifest']).read_text())
if (m['findings'] or m['device']['profile'] != 'devices/er701/distribution.toml' or
        m['device']['profile_sha256'] != sha((p/m['device']['profile']).read_bytes()) or
        k['id'] != cohort['cohort-id'] or k['kernel_release'] != cohort['kernel-release'] or
        k['config_sha256'] != cohort['artifacts']['kernel.config'] or
        k['symvers_sha256'] != cohort['artifacts']['Module.symvers'] or
        k['image_sha256'] != sha(Path('/work/kernel/cohort/Image.gz').read_bytes()) or
        list(m['artifacts'].values()) != [sha(root.read_bytes())]):
    sys.exit('Distribution manifest does not match this trial')
pkgs = dict(installed(tree))
if pkgs != {r['name']:r['version'] for r in m['packages']}:
    sys.exit('Installed package versions differ from the root manifest')
need = {pkg for cap in profile['capabilities'].values() for pkg in cap['packages']}
paths, workers = [], []
# Check the package selected by this source pin, including pre-rename trial inputs.
system = 'luci-app-superconsole-system'
previous = 'luci-app-superconsole-heritage'
selected = (need | pkgs.keys()) & {system, previous}
if selected:
    if len(selected) != 1:
        sys.exit('Mixed system UI package names')
    package, = selected
    makefile = p/'product/superconsole/packages/feed'/package/'Makefile'
    key = 'SC_SYSTEM_RUNTIME_DEPENDS' if package == system else 'SC_HERITAGE_RUNTIME_DEPENDS'
    need.update(makefile.read_text().split(key+':=',1)[1].splitlines()[0].split())
    files = p/'product/superconsole'/('system-ui' if package == system else 'heritage-ui')/'root'
    paths = [f.relative_to(files) for f in files.rglob('*') if f.is_file()]
    if not paths:
        sys.exit('Missing system UI source')
    workers.append('superconsole/diagnostic-run')
if 'modem-runtime-t830' in need or 'modem-runtime-t830' in pkgs:
    need.add('superconsole-t830-helpers')
    workers.extend('modem-t830/workers/'+name for name in
                   ('t830-observer', 't830-session', 't830-radio-at', 't830-measurements'))
if need - pkgs.keys():
    sys.exit('Missing packages: ' + str(sorted(need - pkgs.keys())))
for rel in paths:
    if (files/rel).read_bytes() != (tree/rel).read_bytes():
        sys.exit('System UI payload differs: ' + str(rel))
for binary in workers:
    exe = tree/'usr/libexec'/binary
    data = exe.read_bytes()
    if not (exe.stat().st_mode & 0o111 and data.startswith(b'\x7fELF\x02\x01') and data[18:20] == b'\xb7\x00'):
        sys.exit('Missing executable AArch64 worker: ' + binary)
findings = []
boot, dt = image['check_boot']((out/(c['boot']['partition']+'-unsigned.img')).read_bytes(), c, Path('/work/board'),
                               'kernel-native-board.dtimg', findings)
emmc = image['check_emmc']((out/(c['root']['partition']+'.img')).read_bytes(), root.read_bytes(), c, dt, findings)
fs = image['check_rootfs'](tree, p, dt, findings, c)
report = dict(source=(p/'SOURCE_COMMIT').read_text().strip(), scope='ER701 development only',
              kernel_cohort=k['id'], boot_partition=c['boot']['partition'], root_partition=c['root']['partition'], boot=boot, emmc=emmc, rootfs=fs,
              packages={n:pkgs[n] for n in sorted(need)},
              distribution_manifest_sha256=sha(root.with_name('image-manifest.json').read_bytes()),
              hardware_qualified=False, deployment_authorised=False, findings=findings)
report['heritage_files' if previous in selected else 'system_ui_files'] = len(paths)
(out/'trial.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n')
if findings:
    sys.exit(str(findings))
PY
(cd "$A" && sha256sum "$boot-unsigned.img" "$root.img" > SHA256SUMS.unsigned)
