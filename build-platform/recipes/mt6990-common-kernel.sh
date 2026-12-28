#!/bin/bash
set -euo pipefail
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
C=/work/recipe/src/platform/kernel/common
R=/work/recipe/src/platform/kernel/mt6990
BASE=${SC_KERNEL_BASE_CONFIG:-/work/source/artifacts/verified-kernel3/kernel.config}
SOURCE_PROFILE=${SC_KERNEL_SOURCE_PROFILE:-}
case "$SOURCE_PROFILE" in
    ''|integrated.1|integrated.2|integrated.3) ;;
    *) echo 'Unsupported sealed source profile' >&2; exit 1 ;;
esac
case "${SC_KERNEL_NATIVE_PPE:-0}" in
0|1) ;;
*) echo 'Unsupported native PPE selection' >&2; exit 1 ;;
esac
mkdir -p "$O" "$A"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(uname -m)" = aarch64
test "$(gcc -dumpfullversion)" = 15.2.0
printf '%s\n' '7dc203381674814c246f3775e03b897b40cea094865df28b9e901ec12ed2aff5  '"$BASE" | sha256sum -c -
cp "$BASE" "$O/.config"
if test "$SOURCE_PROFILE" = integrated.1; then
    python3 -I "$R/tools/verify-integrated-source.py" --tree "$L" --lock "$R/integrated-source.lock.json" \
        --receipt "$A/integrated-source-input.json" --wireless-receipt "$A/wireless-calibration-source.json"
    python3 -I - "$A" <<'PYPROOF'
import json,sys
from pathlib import Path
a=Path(sys.argv[1]);proof=json.loads((a/'integrated-source-input.json').read_text())
(a/'native-ppe-source-before-compile.json').write_text(json.dumps({**proof,
 'complete-prepared-inventory-sha256':proof['source-inventory-sha256'],
 'scope':'Sealed combined native PPE/RTL/MMC source; exact rewind to accepted PPE input verified'},indent=2)+'\n')
PYPROOF
elif test "$SOURCE_PROFILE" = integrated.2 || test "$SOURCE_PROFILE" = integrated.3; then
    # Both use the locked v2 tree. Only the successor applies the shared CCCI fix.
    STAGES=()
    if test "$SOURCE_PROFILE" = integrated.3; then STAGES+=(--ccci-control /work/ccci/ccci-control.py); fi
    python3 -I "$R/tools/verify-integrated-source-v2.py" --tree "$L" --lock "$R/integrated-2-source.lock.json" "${STAGES[@]}" \
        --receipt "$A/integrated-source-input.json"
    python3 -I - "$A" "$SOURCE_PROFILE" <<'PYPROOF2'
import json,sys
from pathlib import Path
a=Path(sys.argv[1]);proof=json.loads((a/'integrated-source-input.json').read_text())
fixed = sys.argv[2] == 'integrated.3'
expected = proof['prepared-inventory-sha256' if fixed else 'source-inventory-sha256']
(a/'native-ppe-source-before-compile.json').write_text(json.dumps({**proof,
 'complete-prepared-inventory-sha256':expected,
 'scope':'Sealed integrated.2 input with declared CCCI control correction' if fixed else 'Sealed integrated.2 source'},indent=2)+'\n')
PYPROOF2
else
    python3 -I "$C/wireless/prepare-eeprom.py" --soc mt6990 --tree "$L" --receipt "$A/wireless-calibration-source.json"
fi
if test "$SOURCE_PROFILE" = integrated.2 || test "$SOURCE_PROFILE" = integrated.3; then
    # Product root handoff needs Linux's default early-root layout (dev, dev/console, root; no /init).
    python3 -I "$C/tools/prepare-root-initramfs.py" --output /work/product-bootstrap.cpio --receipt "$A/bootstrap.json"
else
    python3 -I "$C/tools/prepare-empty-initramfs.py" --output /work/product-bootstrap.cpio --receipt "$A/bootstrap.json"
fi
POLICY="$R/config/common-crc.config"
DERIVED="$R/config/crc-derived-settings.json"
EXPECTED_RELEASE=6.18.44-sc-mt6990.1
FEATURE_ARGS=()
FEATURE_PROFILE="$C/features/profiles/er701.json"
CATALOGUE_ARGS=()
case "${SC_KERNEL_WIRELESS_FAMILY:-none}" in
none) ;;
mt7996)
    POLICY=/work/candidate-policy.config
    python3 -I "$C/tools/merge-config-policy.py" --output "$POLICY" --allow-override CONFIG_LOCALVERSION \
        "$R/config/common-crc.config" "$C/config/wireless-mt7996.config" "$R/config/wireless-candidate.config"
    DERIVED="$R/config/wireless-derived-settings.json"
    EXPECTED_RELEASE=6.18.44-sc-mt6990.2
    FEATURE_ARGS=(--profile-overlay "$C/features/profiles/er701-wireless-candidate.overlay.json")
    cp "$POLICY" "$A/candidate-policy.config"
    ;;
rtl8189es)
    POLICY=/work/candidate-policy.config
    python3 -I "$C/tools/merge-config-policy.py" --output "$POLICY" --allow-override CONFIG_LOCALVERSION \
        "$R/config/common-crc.config" "$C/config/wireless-rtl8189es.config" "$R/config/rtl8189es-candidate.config"
    EXPECTED_RELEASE=6.18.44-sc-mt6990.3
    FEATURE_ARGS=(--profile-overlay "$C/features/profiles/er701-rtl8189es.overlay.json")
    cp "$POLICY" "$A/candidate-policy.config"
    ;;
*) printf '%s\n' 'Unsupported common wireless family' >&2; exit 1 ;;
esac
if test "${SC_KERNEL_NATIVE_PPE:-0}" = 1 && test -z "$SOURCE_PROFILE"; then
    test "${SC_KERNEL_WIRELESS_FAMILY:-none}" = none
    POLICY=/work/native-ppe-policy.config
    python3 -I "$C/tools/merge-config-policy.py" --output "$POLICY" --allow-override CONFIG_LOCALVERSION \
        "$R/config/common-crc.config" "$C/config/native-ppe-trial.config" "$R/config/native-ppe-candidate.config"
    DERIVED="$R/config/native-ppe-derived-settings.json"
    EXPECTED_RELEASE=6.18.44-sc-mt6990.4
    FEATURE_ARGS=(--profile-overlay "$C/features/profiles/er701-native-ppe.overlay.json")
    cp "$POLICY" "$A/native-ppe-policy.config"
    python3 -I "$C/wireless/verify-prepared-stage.py" --tree "$L" \
        --wireless-receipt "$A/wireless-calibration-source.json" --lock "$R/native-ppe-source.lock.json" \
        --receipt "$A/native-ppe-source-before-compile.json"
fi
if test "${SC_KERNEL_WIRELESS_FAMILY:-none}" = rtl8189es; then
    python3 -I "$C/wireless/rtl8189es/verify-kernel-source.py" --tree "$L" \
        --rtl-receipt "$A/rtl-linux-source.json" --wireless-receipt "$A/wireless-calibration-source.json" \
        --receipt "$A/rtl-complete-source-before-compile.json"
fi
if test -n "$SOURCE_PROFILE"; then
    test "${SC_KERNEL_NATIVE_PPE:-0}" = 1
    test "${SC_KERNEL_WIRELESS_FAMILY:-none}" = none
    POLICY=/work/integrated-policy.config
    CANDIDATE="$R/config/integrated-candidate.config"
    EXPECTED_RELEASE=6.18.44-sc-mt6990.5
    if test "$SOURCE_PROFILE" = integrated.2; then
        CANDIDATE="$R/config/integrated-2-candidate.config"
        EXPECTED_RELEASE=6.18.44-sc-mt6990.6
    elif test "$SOURCE_PROFILE" = integrated.3; then
        CANDIDATE="$R/config/integrated-3-candidate.config"
        EXPECTED_RELEASE=6.18.44-sc-mt6990.7
    fi
    python3 -I "$C/tools/merge-config-policy.py" --output "$POLICY" --allow-override CONFIG_LOCALVERSION \
        "$R/config/common-crc.config" "$C/config/native-ppe-trial.config" \
        "$C/config/wireless-rtl8189es.config" "$CANDIDATE"
    DERIVED="$R/config/native-ppe-derived-settings.json"
    FEATURE_PROFILE="$C/features/profiles/er701-integrated-candidate.json"
    CATALOGUE_ARGS=(--catalogue "$C/features/catalogue-v2.json")
    cp "$POLICY" "$A/integrated-policy.config"
fi
(cd "$O"; "$L/scripts/kconfig/merge_config.sh" -m -O "$O" "$O/.config" "$POLICY")
make -C "$L" O="$O" olddefconfig
python3 -I "$C/tools/verify-config-transition.py" --before "$BASE" --after "$O/.config" \
    --policy "$POLICY" --derived "$DERIVED" --output "$A/config-transition.json"
if test -n "$SOURCE_PROFILE"; then
    cp "$R/config/integrated-transition-evidence.json" "$A/config-transition-evidence.json"
elif test "${SC_KERNEL_NATIVE_PPE:-0}" = 1; then
    cp "$R/config/native-ppe-transition-evidence.json" "$A/config-transition-evidence.json"
elif test "${SC_KERNEL_WIRELESS_FAMILY:-none}" = mt7996; then
    cp "$R/config/wireless-transition-evidence.json" "$A/config-transition-evidence.json"
else
    cp "$R/config/crc-transition-evidence.json" "$A/config-transition-evidence.json"
fi
release=$(make -s -C "$L" O="$O" kernelrelease)
test "$release" = "$EXPECTED_RELEASE"
make -C "$L" O="$O" -j"$SCBUILD_JOBS" Image.gz modules
cp "$O/.config" "$A/kernel.config"
cp "$O/Module.symvers" "$O/System.map" "$O/modules.order" "$O/modules.builtin" "$O/modules.builtin.modinfo" "$A/"
cp "$O/arch/arm64/boot/Image.gz" "$A/Image.gz"
printf '%s\n' "$release" > "$A/kernel.release"
gcc --version > "$A/compiler.txt"
ld --version > "$A/linker.txt"
python3 -I "$C/tools/verify-cohort.py" --symvers "$A/Module.symvers" --modules "$O" \
    --kernel-release "$release" --config "$A/kernel.config" --output "$A/module-cohort.json"
(cd "$O"; find . -type f -name '*.ko' -print0 | sort -z |
    tar --null -T - --mtime=@0 --owner=0 --group=0 --numeric-owner -czf "$A/modules.tar.gz")
python3 -I "$C/tools/feature-manifest.py" --profile "$FEATURE_PROFILE" "${CATALOGUE_ARGS[@]}" "${FEATURE_ARGS[@]}" \
    --config "$A/kernel.config" --cohort "$A/module-cohort.json" --output "$A/features.json"
if grep -Eq '^CONFIG_CFG80211=[ym]$' "$O/.config"; then
    python3 -I "$C/tools/export-regdb-certs.py" --tree "$L" --config "$O/.config" --output /work/certs
    cp /work/certs/* "$A/"
fi
printf '%s\n' 'New common MT6990 CRC-enabled software cohort; retained kernel3 unchanged' \
    'All modules rebuilt against this new config/symvers; never mix original unversioned modules' \
    'Restored module firmware metadata; empty diagnostic initramfs, no board DT or firmware deployment' > "$A/BUILD-STATUS.txt"
if test "${SC_KERNEL_WIRELESS_FAMILY:-none}" = mt7996; then
    printf '%s\n' 'Independent MT7996-family software candidate; PCI identity, firmware inventory and per-unit calibration remain unqualified' >> "$A/BUILD-STATUS.txt"
fi

if test "${SC_KERNEL_WIRELESS_FAMILY:-none}" = rtl8189es; then
    printf '%s\n' 'Independent selectable RTL8189ES SDIO software candidate; native board binding, per-unit input, RF and firmware admission remain separate' >> "$A/BUILD-STATUS.txt"
fi
