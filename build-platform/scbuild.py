#!/usr/bin/env python3
"""Entry point: python3 -I build-platform/scbuild.py <command> (or scripts/scbuild)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scbuild.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
