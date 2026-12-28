#!/usr/bin/env python3
"""Qualify native runtime consumers against a frozen v3 kernel input; never deploy."""
import argparse
import json
from pathlib import Path
import runpy

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest', type=Path)
    for name in ('kernel-artifacts', 'rootfs', 'rootfs-artifact', 'report'):
        p.add_argument('--'+name, type=Path, required=True)
    a = p.parse_args(); m = json.loads(a.manifest.read_text())
    if m.get('contract-version') != 3: raise ValueError('runtime image contract requires kernel cohort v3')
    base = Path(__file__).resolve().parent
    runpy.run_path(str(base/'verify-artifacts.py'))['verify'](m, a.kernel_artifacts, True, 'platform-alpha')
    result = runpy.run_path(str(base/'assembly-contract.py'))['verify_runtime_image'](
        m, a.rootfs, a.rootfs_artifact, json.loads(a.report.read_text()))
    print(json.dumps(result, sort_keys=True))
