#!/bin/bash
set -euo pipefail
R=/work/recipe/src/platform/kernel/mt6890
A="$SCBUILD_ARTIFACTS"
mkdir -p "$A"
python3 -I "$R/recipe/prepare-reference.py" --tree /work/source/linux --donor /work/donor --receipts "$A"
python3 -I "$R/tests/check_ccci_copy_fault.py" --tree /work/source/linux > "$A/ccci-copy-fault-boundaries.txt"
python3 -I "$R/tests/check_modem_boundaries.py" --tree /work/source/linux > "$A/modem-boundaries.txt"
python3 -I "$R/tests/check_medmcu_resources.py" --tree /work/source/linux > "$A/medmcu-resource-boundaries.txt"
python3 -I "$R/tests/check_medmcu_memory.py" --tree /work/source/linux > "$A/medmcu-memory-boundaries.txt"
python3 -I "$R/tests/check_power_boundaries.py" --tree /work/source/linux > "$A/power-boundaries.txt"
python3 -I "$R/tests/check_clock_debug.py" --tree /work/source/linux > "$A/clock-boundaries.txt"
python3 -I "$R/tests/check_timer_irq.py" --tree /work/source/linux > "$A/timer-irq-boundaries.txt"
python3 -I "$R/tests/check_ethernet_phy.py" --tree /work/source/linux --output /work/phy-model
cp /work/phy-model/CHECK.json "$A/phy-check.json"
cp /work/phy-model/compiler.log "$A/phy-compiler.log"
python3 -I "$R/tests/check_nand_scope.py" --tree /work/source/linux > "$A/nand-boundaries.json"
python3 -I "$R/tests/check_yaffs_remount.py" --tree /work/source/linux > "$A/yaffs-remount.txt"
python3 -I "$R/tests/check_lifecycle.py" --tree /work/source/linux --donor /work/donor > "$A/lifecycle.json"
python3 -I "$R/tests/check_thermal_errors.py" --tree /work/source/linux > "$A/thermal-errors.txt"
python3 -I "$R/tests/check_fan_startup.py" --tree /work/source/linux > "$A/fan-startup-boundaries.txt"
python3 -I "$R/tests/check_pwm.py" --tree /work/source/linux > "$A/pwm-boundaries.txt"
C=/work/recipe/src/platform/kernel/common
python3 -I "$C/wireless/tests/check_eeprom.py" --tree /work/source/linux > "$A/wireless-calibration-boundaries.txt"
python3 -I "$C/tools/reconcile-ubi-integrity.py" --tree /work/source/linux --receipt "$A/ubi-integrity.json"
python3 -I "$C/tests/check_ubi_integrity.py" --tree /work/source/linux > "$A/ubi-integrity-boundaries.txt"
python3 -I "$C/tests/test_bootstrap_policy.py" > "$A/bootstrap-policy.txt" 2>&1
python3 -I "$R/recipe/reconcile-mac-identity.py" --tree /work/source/linux --receipt "$A/mac-identity.json"
python3 -I "$R/tests/check_mac_identity.py" --tree /work/source/linux > "$A/mac-identity-boundaries.txt"
printf '%s\n' 'Offline source boundary checks passed; hardware remains unqualified' > "$A/BUILD-STATUS.txt"
