#!/usr/bin/env python3
"""Exercise the actual driver phase/request code with sanitizer instrumentation."""
import os
from pathlib import Path
import subprocess
import tempfile

base = Path(__file__).resolve().parents[1]
source = r'''
#include <assert.h>
#include <limits.h>
#include <stdio.h>
#include "sequence.h"
int main(void) {
    const unsigned int oracle[] = {1, 3, 2, 6, 4, 12, 8, 9};
    struct sc_stepper_info l = {1, 64, 4000, 10000, 1000, 0, 0, 0};
    struct sc_stepper_move m = {1, 64, 4000, 0};
    unsigned int phase = 7, i, j;
    _Static_assert(sizeof(m) == 16, "stable move layout");
    _Static_assert(sizeof(l) == 32, "stable info layout");
    for (j = 0; j < 100; j++) for (i = 0; i < 8; i++) {
        phase = sc_stepper_phase(phase, 0);
        assert(sc_stepper_mask(phase) == oracle[i]);
    }
    for (j = 0; j < 100; j++) for (i = 0; i < 8; i++) {
        phase = sc_stepper_phase(phase, 1);
        assert(sc_stepper_mask(phase) == oracle[(14 - i) % 8]);
    }
    /* Reversal traverses the adjacent phase, with no skipped/double phase. */
    for (phase = 0; phase < 8; phase++)
        assert(sc_stepper_phase(sc_stepper_phase(phase, 0), 1) == phase);
    for (i = 0; i <= 66; i++) {
        m.steps = i;
        assert(sc_stepper_request_valid(&m, &l) == (i > 0 && i <= 64));
        m.steps = -(int)i;
        assert(sc_stepper_request_valid(&m, &l) == (i > 0 && i <= 64));
    }
    m.steps = INT_MIN; assert(!sc_stepper_request_valid(&m, &l));
    m.steps = INT_MAX; assert(!sc_stepper_request_valid(&m, &l));
    m.steps = 64; m.interval_us = 3999; assert(!sc_stepper_request_valid(&m, &l));
    m.interval_us = 10001; assert(!sc_stepper_request_valid(&m, &l));
    m.interval_us = 10000; assert(sc_stepper_request_valid(&m, &l));
    l.max_duration_ms = 639; assert(!sc_stepper_request_valid(&m, &l));
    l.max_duration_ms = 640; assert(sc_stepper_request_valid(&m, &l));
    m.flags = 1; assert(!sc_stepper_request_valid(&m, &l));
    m.flags = 0; m.version = 2; assert(!sc_stepper_request_valid(&m, &l));
    m.version = 1; l.max_steps = 0; assert(!sc_stepper_request_valid(&m, &l));
    l.max_steps = 65537; assert(!sc_stepper_limits_valid(&l));
    l.max_steps = 65536; l.max_duration_ms = 300001; assert(!sc_stepper_limits_valid(&l));
    l.max_duration_ms = 300000; l.max_interval_us = 1000001; assert(!sc_stepper_limits_valid(&l));
    l.max_interval_us = 1; assert(!sc_stepper_limits_valid(&l));
    l.min_interval_us = 0; assert(!sc_stepper_limits_valid(&l));
    puts("PASS actual-C half-step sequence/reversal, ABI layout, signed extremes, limits and duration bounds");
}
'''
with tempfile.TemporaryDirectory(prefix='stepper-check-') as td:
    root = Path(td)
    (root / 'linux').mkdir()
    (root / 'linux/types.h').write_text('#include <stdint.h>\ntypedef uint32_t __u32; typedef int32_t __s32; typedef uint64_t __u64; typedef int64_t __s64;\n')
    (root / 'linux/ioctl.h').write_text('/* ioctl values are checked by the native kernel compile. */\n')
    (root / 'check.c').write_text(source)
    subprocess.run([os.environ.get('CC', 'cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=address,undefined', '-fno-omit-frame-pointer', '-I', str(root),
                    '-I', str(base), str(root / 'check.c'), '-o', str(root / 'check')], check=True)
    subprocess.run([str(root / 'check')], check=True)
