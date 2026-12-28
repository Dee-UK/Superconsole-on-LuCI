#!/bin/bash
set -euo pipefail
C=/work/recipe/src/platform/kernel/common
M=/work/recipe/src/platform/kernel/mt6890
B=/work/baseline/cohort
A="$SCBUILD_ARTIFACTS"
python3 -I "$C/tools/verify-artifacts.py" "$SC_KERNEL_BASE_MANIFEST" "$B" > "$A/baseline-admission.json"
# Reuse the complete linked Image/modules; only the declarative board changes.
python3 -I "$C/tools/describe-kernel-identity.py" --vmlinux /work/debug/vmlinux \
    --image "$B/Image.gz" --system-map "$B/System.map" --bootstrap /work/debug/product-bootstrap.cpio \
    --embedded /work/debug/initramfs_inc_data --notes /work/verified.notes --output "$A/reused-kernel-identity.json"
python3 -I "$C/tools/prepare-board-dt.py" --board "$B/kernel-native-board.dtb" \
    --contract "$SC_KERNEL_BOARD_POST_CONTRACT" --dtc /work/native/dtc --output /work/phy-board
cp /work/phy-board/kernel-native-board.dtb "$A/kernel-native-board.dtb"
cp /work/phy-board/native-board-dt.json "$A/phy-board-dt.json"
cp "$B/kernel-native-board.dtb" "$A/kernel-pre-phy-board.dtb"
python3 -I "$C/tools/check-mdio-binding.py" --dtb "$A/kernel-native-board.dtb" --contract "$SC_KERNEL_PHY_BINDING_CONTRACT" \
    --config "$B/kernel.config" --system-map "$B/System.map" --out "$A/native-mdio-binding.json"
if python3 -I "$C/tools/check-mdio-binding.py" --dtb "$B/kernel-native-board.dtb" --contract "$SC_KERNEL_PHY_BINDING_CONTRACT" \
    --config "$B/kernel.config" --system-map "$B/System.map" --out /work/invalid-binding.json > "$A/preceding-mdio-rejection.txt" 2>&1; then
    echo 'Preceding fixed-ID C22 board unexpectedly admitted' >&2; exit 1
fi
grep -q 'fixed-ID C22' "$A/preceding-mdio-rejection.txt"
python3 -I "$C/tools/dt-table.py" --dtb "$A/kernel-native-board.dtb" --output "$A/kernel-native-board.dtimg" --receipt "$A/phy-dt-framing.json"
python3 -I "$C/tools/check-power-domains.py" --dtb "$A/kernel-native-board.dtb" --binding /work/native/mt6890-power.h \
    --contract "$M/dts/y5-storage-power-domains.contract.json" --output "$A/phy-power-links.json"
python3 -I "$C/tools/check-native-of-match.py" --dtb "$A/kernel-native-board.dtb" --vmlinux /work/debug/vmlinux \
    --table msdc_of_ids --node /mmc@11230000 --node /mmc@11240000 --out "$A/phy-native-mmc-match.json"
python3 -I "$C/tools/check-lk-root-handoff.py" --dtb "$A/kernel-native-board.dtb" --config "$B/kernel.config" \
    --inventory "$M/dts/y5-storage-reference.json" --contract "$M/dts/y5-lk-root.contract.json" \
    --lk-board-header /work/lk/target/evb6890v1_64_cpe_emmc/include/boot_part.h --out "$A/phy-lk-root-handoff.json"
mkdir /work/memory-admission
cp "$B/Image.gz" "$B/kernel.config" "$B/sspm-source.json" "$B/sspm-regression-tests.txt" /work/memory-admission/
cp "$A/kernel-native-board.dtb" "$A/kernel-native-board.dtimg" /work/memory-admission/
python3 -I "$C/reserved-memory/qualify.py" --artifacts /work/memory-admission --dtb kernel-native-board.dtb \
    --dtimg kernel-native-board.dtimg --output "$A/phy-boot-memory.json"
cp /work/native/provenance.json "$A/native-tool-provenance.json"
printf '%s\n' 'Native MDIO C45 board correction; exact prior linked kernel/modules/bootstrap reused.' \
    'No driver, PHY register policy, clock, voltage, firmware or device change; hardware binding/traffic trial remains separate.' > "$A/PHY-BUILD-STATUS.txt"
