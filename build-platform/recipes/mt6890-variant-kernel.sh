#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
variant=${SC_KERNEL_VARIANT:?select the target board explicitly}
switching=${SC_KERNEL_SWITCHING_IMPL:-swconfig-mt753x}
case "$variant:$switching" in
    e5-250ma:swconfig-mt753x|e5-250ma:dsa-mt7530|y5-210mu:none) ;;
    *) echo 'Unsupported variant/switch implementation' >&2; exit 1 ;;
esac
variant_args=()
case "$switching" in
    swconfig-mt753x|none) ;;
    dsa-mt7530) variant_args=(--switching dsa-mt7530) ;;
    *) echo 'Unsupported switching implementation' >&2; exit 1 ;;
esac
mv /work/source/linux-6.12.112 /work/source/linux
python3 -I "$R/recipe/compose-bsp.py" --tree /work/source/linux \
    --reference /work/reference/linux --receipt "$A/bsp-composition.json"
mkdir /work/source/reference
cp /work/reference/reference/kernel.config /work/reference/reference/Module.symvers /work/source/reference/
python3 -I "$R/recipe/prepare-reference.py" --tree /work/source/linux --donor /work/donor --receipts "$A"
python3 -I "$R/recipe/reconcile-mac-identity.py" --tree /work/source/linux --receipt "$A/mac-identity.json"
if [ "${SC_KERNEL_NATIVE_DT_MACS:-0}" = 1 ]; then
    test "$switching" != dsa-mt7530
    python3 -I "$R/recipe/reconcile-static-macs.py" --tree /work/source/linux --receipt "$A/static-mac-source.json"
    python3 -I "$R/tests/check_static_macs.py" --tree /work/source/linux --no-sanitize > "$A/static-mac-boundaries.txt"
fi
if [ "$switching" = dsa-mt7530 ]; then
    python3 -I "$R/recipe/reconcile-dsa.py" --tree /work/source/linux --receipt "$A/dsa-source.json"
    python3 -I "$R/tests/check_dsa.py" --tree /work/source/linux --no-sanitize > "$A/native-dsa-boundaries.txt"
fi
python3 -I "$R/recipe/wire-gpio-buttons.py" --tree /work/source/linux --source /work/buttons/gpio-button-hotplug.c --receipt "$A/gpio-buttons.json"
cat "$R/config/feature-buttons-uevent.config" /work/recipe/src/platform/kernel/common/config/module-metadata.config > /work/native-features.config
python3 -I "$R/tools/variant-config.py" "$variant" "${variant_args[@]}" >> /work/native-features.config
if [ "${SC_KERNEL_TM1646:-0}" = 1 ]; then
    python3 -I /work/recipe/src/platform/kernel/common/display/tm1646/prepare-driver.py \
        --tree /work/source/linux --soc mt6890 --receipt "$A/native-display-source.json"
    cat /work/recipe/src/platform/kernel/common/config/numeric-display-tm1646.config >> /work/native-features.config
fi
export SC_KERNEL_CONFIG_FRAGMENT=/work/native-features.config
C=/work/recipe/src/platform/kernel/common
if [ "${SC_KERNEL_SPI_RGB_CHAIN:-0}" = 1 ]; then
    python3 -I "$C/leds/spi-rgb-chain/prepare-driver.py" --tree /work/source/linux --receipt "$A/native-rgb-source.json"
    cat "$C/config/led-strip-spi.config" >> /work/native-features.config
fi
if [ "${SC_KERNEL_GPIO_PHASE_STEPPER:-0}" = 1 ]; then
    python3 -I "$C/motor/gpio-phase-stepper/prepare-driver.py" --tree /work/source/linux --receipt "$A/native-stepper-source.json"
    printf '%s\n' CONFIG_GPIO_PHASE_STEPPER=y >> /work/native-features.config
fi
feature_profile=${SC_KERNEL_FEATURE_PROFILE:-$C/features/profiles/$variant.json}
if [ "${SC_KERNEL_NATIVE_THERMAL_POLICY:-0}" = 1 ]; then
    python3 -I "$C/cooling/failsafe/prepare.py" --tree /work/source/linux --out "$A/cooling-failsafe-source.json"
    python3 -I "$C/cooling/failsafe/check-resume.py" --reference /work/source/linux/drivers/hwmon/pwm-fan.c --no-sanitize --out "$A/cooling-resume-model.json"
    python3 -I "$C/cooling/failsafe/check.py" --no-sanitize --out "$A/cooling-fault-floor-model.json"
    python3 -I "$C/cooling/failsafe/check-bindings.py" --no-sanitize --out "$A/cooling-binding-model.json"
    cat "$C/config/thermal-failsafe.config" >> /work/native-features.config
fi
if [ "${SC_KERNEL_CELLULAR_SOFTWARE_FALLBACK:-0}" = 1 ]; then
    python3 -I "$C/net/cellular/check-fallback.py" --reference /work/source/linux/drivers/misc/mediatek/eccci/hif/ccci_hif_dpmaif.c \
        --out "$A/cellular-rx-regression.json" --no-sanitize > "$A/cellular-rx-regression.txt" 2>&1
    python3 -I "$C/net/cellular/prepare-software-fallback.py" --tree /work/source/linux --out "$A/cellular-rx-source.json"
fi
if [ "${SC_KERNEL_BOOT_CONTROL_NANDX:-0}" = 1 ]; then
    python3 -I "$C/storage/mediatek/nandx-pm/check-probe.py" --reference /work/source/linux/drivers/mtd/nandx/driver/kernel/driver.c \
        --no-sanitize --out "$A/nand-probe-regression.json"
    python3 -I "$C/boot-control/nandx/check-transport.py" --reference /work/source/linux/drivers/mtd/nandx \
        --no-sanitize --out "$A/boot-success-transport-model.json"
    python3 -I "$C/boot-control/nandx/prepare-transport.py" --tree /work/source/linux --out "$A/boot-success-source.json"
    cat "$C/boot-control/nandx.config" >> /work/native-features.config
fi
if [ "${SC_KERNEL_NATIVE_PPE:-0}" = 1 ]; then
    P="$C/ppe"
    python3 -I "$P/compat/prepare-path-abi.py" --soc mt6890 --tree /work/source/linux --baseline /work/source/linux/include/linux/sc_ppe_path_before.private.h --receipt "$A/path-abi-source.json"
    python3 -I "$P/ccmni/prepare-native-path.py" --soc mt6890 --tree /work/source/linux --receipt "$A/native-path-source.json"
    python3 -I "$P/core/prepare-resources.py" --soc mt6890 --tree /work/source/linux --receipt "$A/resource-source.json"
    python3 -I "$P/host/prepare-native-core.py" --soc mt6890 --tree /work/source/linux --receipt "$A/native-core-source.json"
    python3 -I "$P/mdma/prepare-native-med.py" --soc mt6890 --tree /work/source/linux --receipt "$A/med-owner-source.json"
    python3 -I "$P/host/prepare-native-eth.py" --soc mt6890 --tree /work/source/linux --receipt "$A/eth-host-source.json"
    cat "$C/config/native-ppe-trial.config" >> /work/native-features.config
fi
case "${SC_KERNEL_NATIVE_PPE_SOFTWARE_RX:-0}" in
    0) ;;
    1)
        test "${SC_KERNEL_NATIVE_PPE:-0}" = 1
        printf '%s\n' CONFIG_MTK_PPE_NATIVE_SOFTWARE_RX=y >> /work/native-features.config
        ;;
    *) echo 'Invalid native software receive selection' >&2; exit 1 ;;
esac
if [ "$variant" = e5-250ma ]; then
    python3 -I "$C/tools/reconcile-ubi-integrity.py" --tree /work/source/linux --receipt "$A/ubi-integrity.json"
    python3 -I "$C/tools/prepare-ubi-bootstrap.py" --source /work/reference/bootstrap94.private.cpio \
        --init "$C/bootstrap/ubi-init.sh" --policy "$C/bootstrap/ubi-policy.sh" \
        --profile "$R/config/e5-ubi-bootstrap.profile" --output /work/product-bootstrap.cpio --receipt "$A/bootstrap.json"
else
    python3 -I "$C/tools/prepare-root-initramfs.py" --output /work/product-bootstrap.cpio --receipt "$A/bootstrap.json"
fi
export SC_KERNEL_INITRAMFS=/work/product-bootstrap.cpio

bash /work/compiler/e5-kernel.sh
if [ "${SC_KERNEL_NATIVE_PPE_SOFTWARE_RX:-0}" = 1 ]; then
    grep -qx CONFIG_MTK_PPE_NATIVE_SOFTWARE_RX=y /work/output/.config
fi
if [ "$variant" = e5-250ma ]; then grep -qx 'CONFIG_SENSORS_PWM_FAN=y' /work/output/.config; fi
python3 -I "$R/tools/variant-config.py" "$variant" "${variant_args[@]}" --check /work/output/.config > "$A/variant-config-check.txt"
python3 -I /work/recipe/src/platform/kernel/common/tools/verify-cohort.py \
    --symvers /work/output/Module.symvers --modules /work/output --kernel-release 6.12.112 \
    --output "$A/module-cohort.json"
cp /work/output/modules.builtin /work/output/modules.builtin.modinfo /work/output/modules.order "$A/"
printf '%s\n' 'Common source composition, quality changes and native module gate: PASS' \
    "Profile: $variant; no board hardware qualification or deployment authorization" \
    'Full K2-K7 reconciliation, per-board integration and hardware qualification remain open' >> "$A/BUILD-STATUS.txt"

overlay_args=()
if [ "$variant" = e5-250ma ]; then
    make -C /work/source/linux O=/work/output ARCH=arm64 scripts_dtc
    if [ "$switching" = dsa-mt7530 ]; then
        python3 -I "$R/tools/prepare-dsa-dt.py" --board /work/board --profile /work/recipe/src/platform/kernel/common/features/profiles/e5-250ma.json \
            --addon "$R/dts/e5-dsa.dtsi" --fan-addon "$R/dts/e5-fan.dtsi" --fan-proof /work/fan-proof/fan-source-binding.json \
            --dtc /work/output/scripts/dtc/dtc --output /work/native-dt
        if [ -z "${SC_KERNEL_FEATURE_PROFILE:-}" ]; then
            overlay_args=(--profile-overlay /work/recipe/src/platform/kernel/common/features/profiles/e5-dsa-candidate.overlay.json)
        fi
    else
        python3 -I "$R/tools/prepare-fan-dt.py" --board /work/board --profile /work/recipe/src/platform/kernel/common/features/profiles/e5-250ma.json \
            --addon "$R/dts/e5-fan.dtsi" --source-proof /work/fan-proof/fan-source-binding.json --dtc /work/output/scripts/dtc/dtc --output /work/native-dt
    fi
    # Keep fan/DSA transformation receipts as intermediate stages. Only the final
    # DT artifacts, with unit EEPROM and unused embedded MAC removed, are released.
    dtb=(/work/native-dt/*.dtb)
    dtimg=(/work/native-dt/*.dtimg)
    test "${#dtb[@]}" -eq 1
    test "${#dtimg[@]}" -eq 1
    python3 -I "$C/wireless/prepare-calibration-dt.py" --dtb "${dtb[0]}" --dtimg "${dtimg[0]}" \
        --profile "$C/features/profiles/e5-250ma.json" --dtc /work/output/scripts/dtc/dtc --output /work/calibration-dt
    cp /work/native-dt/*.json "$A/"
    cp /work/calibration-dt/* "$A/"
    cp /work/fan-proof/fan-source-binding.json "$A/"
    if [ -n "${SC_KERNEL_BOARD_POST_CONTRACT:-}" ]; then
        python3 -I "$C/tools/prepare-board-dt.py" --board /work/calibration-dt/kernel-runtime-calibration.dtb \
            --contract "$SC_KERNEL_BOARD_POST_CONTRACT" --dtc /work/output/scripts/dtc/dtc --output /work/selected-board
        python3 -I "$C/tools/dt-table.py" --dtb /work/selected-board/kernel-native-board.dtb \
            --output /work/selected-board/kernel-native-board.dtimg --receipt /work/selected-board/native-board-table.json
        cp /work/selected-board/* "$A/"
        mv "$A/wireless-calibration-dt.json" "$A/wireless-calibration-stage.json"
        python3 -I "$C/wireless/prepare-calibration-dt.py" --verify-final \
            --dtb /work/selected-board/kernel-native-board.dtb --dtimg /work/selected-board/kernel-native-board.dtimg \
            --profile "$feature_profile" --output /work/final-calibration-verification
        cp /work/final-calibration-verification/wireless-calibration-dt.json "$A/"
        # Only the selected final board pair is eligible for later assembly.
        rm "$A/kernel-runtime-calibration.dtb" "$A/kernel-runtime-calibration.dtimg"
    fi
fi
if [ -n "${SC_KERNEL_BOARD_CONTRACT:-}" ]; then
    test "$variant" = y5-210mu
    test "${SC_KERNEL_NATIVE_DT_MACS:-0}" = 1
    test "${SC_KERNEL_TM1646:-0}" = 1
    make -C /work/source/linux O=/work/output ARCH=arm64 scripts_dtc
    export SC_DTC=/work/output/scripts/dtc/dtc
    python3 -I "$C/tests/test_board_dt.py" > "$A/board-contract-tests.txt" 2>&1
    python3 -I "$C/tools/prepare-board-dt.py" --board /work/board/y5-reference.dtb \
        --contract "$SC_KERNEL_BOARD_CONTRACT" --dtc "$SC_DTC" --output /work/native-board
    python3 -I - "$C" /work/native-board "$SC_DTC" <<'PY'
import hashlib,json,runpy,sys
from pathlib import Path
c,out,dtc=map(Path,sys.argv[1:]);board=out/'kernel-native-board.dtb';before=board.read_bytes()
profile=c/'features/profiles/y5-210mu.json'
after,receipt=runpy.run_path(str(c/'tools/prepare-firmware-bindings.py'))['from_profile'](before,profile,dtc)
reserve=runpy.run_path(str(c/'tools/prepare-board-dt.py'))['reservations']
if reserve(before)!=reserve(after):raise ValueError('firmware service reservation change')
(out/'kernel-normalized-board.dtb').write_bytes(before)
board.write_bytes(after)
(out/'firmware-services-dt.json').write_text(json.dumps(receipt,indent=2)+'\n')
(out/'final-board-dt.json').write_text(json.dumps({'version':1,'sha256':hashlib.sha256(after).hexdigest(),'native-normalization':'native-board-dt.json','provider-bindings':'firmware-services-dt.json','per-unit-identity-provider-qualified':False,'firmware-ready':False,'hardware-qualified':False,'deployment-authorised':False},indent=2)+'\n')
PY
    cp /work/native-board/* "$A/"
    overlay_args=(--profile-overlay /work/recipe/src/platform/kernel/common/features/profiles/y5-native-candidate.overlay.json)
fi
python3 -I /work/recipe/src/platform/kernel/common/tools/feature-manifest.py \
    --profile "$feature_profile" \
    "${overlay_args[@]}" --config /work/output/.config --cohort "$A/module-cohort.json" --output "$A/features.json"

if grep -Eq '^CONFIG_CFG80211=[ym]$' /work/output/.config; then
    python3 -I "$C/tools/export-regdb-certs.py" \
        --tree /work/source/linux --config /work/output/.config --output /work/certs
    cp /work/certs/* "$A/"
fi
