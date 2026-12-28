#!/usr/bin/env python3
"""Compatibility entry point; the common LK signer has one implementation."""
from pathlib import Path
import runpy
api = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'common/sign-lk-boot.py'))
if __name__ == '__main__':
    api['main']()
else:
    globals().update({k: v for k, v in api.items() if not k.startswith('__')})
