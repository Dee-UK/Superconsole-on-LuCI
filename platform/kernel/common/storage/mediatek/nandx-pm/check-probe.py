#!/usr/bin/env python3
"""Exercise the actual composed NAND probe, including the KR-13 PMT dependency."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent
PM = runpy.run_path(str(BASE/'prepare.py'))
TRANSPORT = runpy.run_path(str(BASE.parents[2]/'boot-control/nandx/prepare-transport.py'))


def check(reference, sanitize=True):
    source = TRANSPORT['transform']('driver/kernel/driver.c', PM['transform'](reference.read_bytes())).decode()
    probe = PM['function'](source, 'nand_probe')
    # The composed probe retains vendor disabled legacy blocks; let the C
    # preprocessor remove those, exactly as in the native build.
    hold = '\tpm_runtime_get_noresume(&pdev->dev);'
    variants = [('actual', probe),
                ('missing-probe-hold', probe.replace(hold, '')),
                ('optional-provider-fatal', probe.replace('if (ab0_ret)\n', 'if (ab0_ret) return ab0_ret;\n\t\tif (ab0_ret)\n'))]
    # Recreate the actual KR-13 order without disabling the checked I/O path.
    setup_start = probe.index('\tret = pm_runtime_set_active(')
    setup_end = probe.index('\tret = mtd_device_parse_register(', setup_start)
    setup = probe[setup_start:setup_end]
    old_order = probe.replace(setup, '').replace('\tget_bbt_goodblocks_num(&nfc->info);', setup+'\tget_bbt_goodblocks_num(&nfc->info);')
    variants.append(('kr13-late-PM', old_order))
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for name, routine in variants:
            c = root/(name+'.c'); exe = root/name
            c.write_text((BASE/'probe-model.c').read_text().replace('/* PROBE */', routine))
            build = subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O1',
                                    *(['-fsanitize=address,undefined'] if sanitize else []),
                                    str(c), '-o', str(exe)], capture_output=True, text=True, timeout=30)
            if build.returncode: raise ValueError('probe fixture compilation: '+build.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            if name == 'actual':
                match = re.search(r'PASS NANDX_PROBE (\d+) cases', ran.stdout)
                if ran.returncode or not match: raise ValueError('actual probe regression: '+ran.stderr)
                cases = int(match[1])
            elif not ran.returncode: raise ValueError('unsafe probe admitted: '+name)
    return {'version': 1, 'actual-probe-cases': cases, 'unsafe-controls-rejected': len(variants)-1,
            'prepared-probe-sha256': hashlib.sha256(probe.encode()).hexdigest(),
            'PM-enabled-before-PMT': True, 'probe-power-reference-held': True,
            'optional-provider-errors-preserve-partitions': True,
            'PM-and-MTD-error-unwind-balanced': True, 'sanitizers': sanitize,
            'scope': 'Actual prepared probe; PM, NAND, partition registration and provider boundaries modeled',
            'hardware-accessed': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference', type=Path, required=True)
    p.add_argument('--no-sanitize', action='store_true'); p.add_argument('--out', type=Path)
    a = p.parse_args(); result = check(a.reference, not a.no_sanitize)
    if a.out:
        if a.out.exists(): raise ValueError('preserve prior probe evidence')
        a.out.write_text(json.dumps(result, indent=2)+'\n')
    print(f"PASS {result['actual-probe-cases']} actual probe cases and {result['unsafe-controls-rejected']} controls")
