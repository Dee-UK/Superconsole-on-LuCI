#!/bin/bash
set -euo pipefail
P=/work/recipe/src/platform/kernel/common/motor/gpio-phase-stepper
A="$SCBUILD_ARTIFACTS"
cc -std=c11 -Os -Wall -Wextra -Werror -pthread -static "$P/bench.c" -o "$A/stepper-bench" > "$A/compile.log" 2>&1
readelf -h "$A/stepper-bench" > "$A/ELF-header.txt"
readelf -l "$A/stepper-bench" > "$A/ELF-program-headers.txt"
grep -q AArch64 "$A/ELF-header.txt"
! grep -q INTERP "$A/ELF-program-headers.txt"
python3 -I "$P/tests/check_bench.py" "$A/stepper-bench" > "$A/bench-refusal-tests.txt" 2>&1
printf '%s\n' 'Operator-only static ARM64 client; one relative request capped at8 steps/200ms.' \
  'Native argument/no-device refusal checked. No kernel ioctl or hardware tested.' \
  'Not a product modem/motor service or firmware file; approved RAM trial use only.' > "$A/BUILD-STATUS.txt"
