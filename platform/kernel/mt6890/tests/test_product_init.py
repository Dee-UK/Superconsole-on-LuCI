#!/usr/bin/env python3
"""Execute the actual LPM dispatcher, including failures and paired cleanup."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
RECIPE = runpy.run_path(str(BASE/'recipe/reconcile-product-init.py'))

HARNESS = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#define __init
#define __exit
#define IS_ENABLED(x) (x)
#define late_initcall_sync(x)
#define pr_warn(...) (++warnings)
static int failure, warnings;
static unsigned started, finished;
static void __set_bit(int b, unsigned long *v) { *v |= 1UL << b; }
static int test_bit(int b, unsigned long *v) { return !!(*v & (1UL << b)); }
static int test_and_clear_bit(int b, unsigned long *v) {
    int old = test_bit(b, v); *v &= ~(1UL << b); return old;
}
static int start(int id) {
    assert(!(started & (1U << id)));
    if (failure == id + 1) return -100 - id;
    started |= 1U << id; return 0;
}
static void stop(int id) {
    assert(started & (1U << id)); assert(!(finished & (1U << id)));
    finished |= 1U << id;
}
#define STUB(name, id) static int name(void) { return start(id); }
#define EXIT(name, id) static void name(void) { stop(id); }
STUB(mt6890_dbg_fs_init, 0) EXIT(mt6890_dbg_fs_exit, 0)
STUB(mtk_cpupm_dbg_init, 1) EXIT(mtk_cpupm_dbg_exit, 1)
STUB(lpm_dbg_common_fs_init, 2) EXIT(lpm_dbg_common_fs_exit, 2)
STUB(mt6890_power_gs_init, 3) EXIT(mt6890_power_gs_deinit, 3)
STUB(lpm_dbg_pm_init, 4) EXIT(lpm_dbg_pm_exit, 4)
STUB(mt6890_lpm_trace_init, 5) EXIT(mt6890_lpm_trace_deinit, 5)
STUB(lpm_logger_init, 6) EXIT(lpm_logger_deinit, 6)
'''

MAIN = r'''
int main(void) {
    unsigned expected = 3;
    if (CONFIG_MTK_BSP_DIAGNOSTICS) expected |= 0x74;
    if (CONFIG_MTK_BSP_DIAGNOSTICS && CONFIG_MTK_LPM_GS_DUMP_SUPPORT) expected |= 8;
    if (CONFIG_MTK_LPM_DEVELOPMENT_DEFER) expected = 0;
    for (failure = 0; failure <= 7; failure++) {
        int ret, failed;
        started = finished = warnings = 0; mt6890_lpm_stages = 0;
        /* An exit before initialization must have no side effects. */
        mt6890_dbg_exit();
        ret = mt6890_dbg_init();
#ifndef MTK_LPM_MODE_MODULE
        if (!ret) ret = mt6890_dbg_late_initcall();
#endif
        failed = failure && (expected & (1U << (failure - 1)));
        assert(ret == (failed ? -99 - failure : 0));
        assert(warnings == CONFIG_MTK_LPM_DEVELOPMENT_DEFER);
        if (!failed) assert(started == expected);
        mt6890_dbg_exit();
        assert(finished == started); assert(mt6890_lpm_stages == 0);
        mt6890_dbg_exit(); /* cleanup is idempotent */
    }
    puts("native/default, diagnostic, deferral, error and cleanup paths pass");
    return 0;
}
'''


class ProductInit(unittest.TestCase):
    def test_actual_lpm_lifecycle(self):
        code = HARNESS + (BASE/'recipe/product-lpm-init.inc').read_text() + MAIN
        with tempfile.TemporaryDirectory() as tmp:
            src, exe = Path(tmp)/'lifecycle.c', Path(tmp)/'lifecycle'
            src.write_text(code)
            for diagnostics in (0, 1):
                for defer in (0, 1):
                    for gs in (0, 1):
                        for module in (0, 1):
                            with self.subTest(diagnostics=diagnostics, defer=defer, gs=gs, module=module):
                                cmd = ['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                                       '-Wno-unused-function',
                                       f'-DCONFIG_MTK_BSP_DIAGNOSTICS={diagnostics}',
                                       f'-DCONFIG_MTK_LPM_DEVELOPMENT_DEFER={defer}',
                                       f'-DCONFIG_MTK_LPM_GS_DUMP_SUPPORT={gs}']
                                if module:
                                    cmd.append('-DMTK_LPM_MODE_MODULE=1')
                                subprocess.run(cmd+[str(src), '-o', str(exe)], check=True, capture_output=True)
                                subprocess.run([str(exe)], check=True, capture_output=True)

    def test_default_config_is_not_development(self):
        kconfig = (BASE/'recipe/product-diagnostics.kconfig').read_text()
        self.assertEqual(kconfig.count('default n'), 2)
        self.assertEqual(kconfig.count('depends on DEBUG_KERNEL'), 2)
        for fragment in (BASE/'config').glob('*.config'):
            for name in ('MTK_BSP_DIAGNOSTICS', 'MTK_LPM_DEVELOPMENT_DEFER'):
                self.assertNotIn('CONFIG_'+name+'=y', fragment.read_text())


def check_tree(root):
    lock = json.loads((BASE/'product-init.lock.json').read_text())
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp).resolve()/'linux'
        for p, row in lock['files'].items():
            raw = (root/p).read_bytes()
            if hashlib.sha256(raw).hexdigest() != row['before']:
                raise ValueError('unexpected test preimage: '+p)
            dest = tree/p
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
        # A late mismatch must be rejected before any earlier file changes.
        last = next(reversed(lock['files']))
        (tree/last).write_bytes(b'corrupt')
        try:
            RECIPE['reconcile'](tree, lock)
        except ValueError:
            pass
        else:
            raise AssertionError('changed source admitted')
        first = next(iter(lock['files']))
        assert hashlib.sha256((tree/first).read_bytes()).hexdigest() == lock['files'][first]['before']
        shutil.copyfile(root/last, tree/last)
        RECIPE['reconcile'](tree, lock)
        for p, row in lock['files'].items():
            assert hashlib.sha256((tree/p).read_bytes()).hexdigest() == row['after']
        scp = (tree/'drivers/pmdomain/mediatek/mtk-scpsys.c').read_text()
        eth = scp.split('[MT6890_POWER_DOMAIN_ETH] = {', 1)[1].split('\n\t},', 1)[0]
        assert '.caps = MTK_SCPD_BYPASS_INIT_ON,' in eth
        assert scp.count('.caps = MTK_SCPD_BYPASS_INIT_ON,') == 1
        assert 'if (MTK_SCPD_CAPS(scpd, MTK_SCPD_BYPASS_INIT_ON))\n\t\t\ton = false;' in scp
        # Cleanup now serves initialization unwind as well as module exit.
        # A transitive .exit.text reference is unsafe in a built-in kernel.
        for p in lock['files']:
            if any(name in p for name in ('mtk_cpupm_dbg.c', 'lpm_dbg_cpuidle_status.c',
                                         'mtk_cpuidle_cpc.c', 'mtk_cpuidle_cpc.h')):
                assert 'void __exit ' not in (tree/p).read_text(), p
        s = (tree/'drivers/regulator/core.c').read_text()
        assert 'static bool regulator_ignore_unused;' in s
        assert '__setup("regulator_ignore_unused", regulator_ignore_unused_setup)' in s
        s = (tree/'drivers/clk/mediatek/clk-mt6890.c').read_text()
        for name in ('TMR', 'AP'):
            block = s[s.index('.id = CLK_IFRAO_PMIC_'+name+'_SET'):].split('\n\t},', 1)[0]
            assert 'CLK_IS_CRITICAL' not in block
        print('exact source transformation and late mismatch rejection pass')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tree', type=Path)
    args = parser.parse_args()
    if args.tree:
        check_tree(args.tree)
    unittest.main(argv=['test_product_init'], verbosity=2)
