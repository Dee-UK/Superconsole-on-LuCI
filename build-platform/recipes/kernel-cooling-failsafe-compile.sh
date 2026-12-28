#!/bin/bash
set -euo pipefail
L=/work/source/linux
O=/work/output
A="$SCBUILD_ARTIFACTS"
C=/work/recipe/src/platform/kernel/common/cooling/failsafe
mkdir -p "$O" "$A"
export ARCH=arm64 KBUILD_BUILD_USER=superconsole KBUILD_BUILD_HOST=scbuild
export KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu Nov 26 00:00:00 UTC 2026' SOURCE_DATE_EPOCH=0
export PAHOLE=/nonexistent/pahole
unset CROSS_COMPILE CC CXX LD AS HOSTCC HOSTCXX
test "$(gcc -dumpfullversion)" = 15.2.0
python3 -I "$C/check.py" --no-sanitize --out "$A/cooling-fault-floor-model.json" > "$A/model.log" 2>&1
python3 -I "$C/check-bindings.py" --no-sanitize --out "$A/cooling-binding-model.json" > "$A/bindings-model.log" 2>&1
python3 -I "$C/prepare.py" --tree "$L" --out "$A/cooling-failsafe-source.json" \
    --source-lock "${SC_COOLING_SOURCE_LOCK:-$C/source.lock.json}"
python3 -I "$C/check-resume.py" --reference "$L/drivers/hwmon/pwm-fan.c" --source-lock "${SC_COOLING_SOURCE_LOCK:-$C/source.lock.json}" \
    --no-sanitize --out "$A/cooling-resume-model.json"
cp "${SC_COOLING_REFERENCE_CONFIG:-/work/source/reference/kernel.config}" "$O/.config"
"$L/scripts/config" --file "$O/.config" --set-str INITRAMFS_SOURCE '' --disable DEBUG_INFO_BTF \
    --enable HWMON --enable PWM --enable SENSORS_PWM_FAN
for mode in enabled disabled; do
    if [ "$mode" = enabled ]; then
        "$L/scripts/config" --file "$O/.config" --enable SC_THERMAL_CDEV_FAILSAFE
    else
        "$L/scripts/config" --file "$O/.config" --disable SC_THERMAL_CDEV_FAILSAFE
    fi
    make -C "$L" O="$O" olddefconfig > "$A/$mode-configure.log" 2>&1
    make -C "$L" O="$O" -j"$SCBUILD_JOBS" prepare > "$A/$mode-prepare.log" 2>&1
    cp "$O/.config" "$A/$mode.config"
    for item in thermal/thermal_core thermal/thermal_helpers thermal/gov_step_wise thermal/gov_power_allocator hwmon/pwm-fan; do
        name=${item##*/}
        make -C "$L" O="$O" -j"$SCBUILD_JOBS" "drivers/$item.o" > "$A/$mode-$name.log" 2>&1
        cp "$O/drivers/$item.o" "$A/$mode-$name.o"
    done
done
gcc --version > "$A/compiler.txt"
python3 -I - "$A" <<'PY'
import hashlib,json,sys
from pathlib import Path
a=Path(sys.argv[1]);objects={}
for mode in ['enabled','disabled']:
    config=(a/(mode+'.config')).read_text()
    required='CONFIG_SC_THERMAL_CDEV_FAILSAFE=y\n' if mode=='enabled' else '# CONFIG_SC_THERMAL_CDEV_FAILSAFE is not set\n'
    if required not in config or 'CONFIG_SENSORS_PWM_FAN=y\n' not in config:
        raise ValueError('native cooling feature selection differs')
    for name in ['thermal_core','thermal_helpers','gov_step_wise','gov_power_allocator','pwm-fan']:
        log=(a/(mode+'-'+name+'.log')).read_text()
        if any(s in log for s in [': warning:',': error:',': fatal error:']): raise ValueError('native cooling diagnostics: '+name)
        key=mode+'-'+name+'.o';objects[key]=hashlib.sha256((a/key).read_bytes()).hexdigest()
if objects['enabled-pwm-fan.o']==objects['disabled-pwm-fan.o']: raise ValueError('optional fan implementation did not differ')
(a/'native-cooling-failsafe-api.json').write_text(json.dumps({'version':1,'scope':'Optional native cooling core/PWM-fan API compilation only',
 'objects':objects,'compiler-warnings':0,'selected-and-unselected-modes-compiled':True,
 'normal-governor-sources-changed':False,'full-kernel-linked':False,'board-curve-or-DT-changed':False,
 'cohort-activated':False,'hardware-qualified':False},indent=2)+'\n')
PY
printf '%s\n' 'Optional reusable native thermal sensor fault floor for PWM fans. Direct selected/unselected core, governor and fan API checks only. No temperature curve, calibrated minimum duty, DT/cohort activation, firmware assembly or device operation.' > "$A/BUILD-STATUS.txt"
