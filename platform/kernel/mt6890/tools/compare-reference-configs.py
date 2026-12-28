"""Compare the preserved MT6890 Kconfig baselines for subsystem review."""
import argparse
import hashlib
import json
from pathlib import Path
import re

# See build-platform/recipes/e5-kernel.sh and heritage docs/Y5-LINUX612-OPERATIONAL.md.
E5 = "3e0734a7021db05ab1c2c42c739fd091741fa61985a00baa47c6e11baf6d3275"
Y5 = "39a4121afc9ecf17d290bf8a11b23e1231ddbbdf0348b634555ae8f6c3d29238"


def load_config(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"{path}: does not match the reference SHA-256 {digest}")
    symbols = {}
    for line in data.decode().splitlines():
        assigned = re.fullmatch(r"(CONFIG_\w+)=(.*)", line)
        disabled = re.fullmatch(r"# (CONFIG_\w+) is not set", line)
        if assigned:
            key, value = assigned.groups()
        elif disabled:
            key, value = disabled[1], "n"
        else:
            continue
        if key in symbols:
            raise ValueError(f"{path}: duplicate {key}")
        symbols[key] = value
    return symbols


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--e5", type=Path, required=True, help="persistent94 reference/kernel.config")
    parser.add_argument("--y5", type=Path, required=True, help="decompressed build8 config")
    args = parser.parse_args()
    try:
        e5 = load_config(args.e5, E5)
        y5 = load_config(args.y5, Y5)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    keys = e5.keys() | y5.keys()
    # A missing symbol differs from an explicit disabled symbol in a generated config.
    delta = {k: {"e5": e5.get(k), "y5": y5.get(k)}
             for k in sorted(keys) if e5.get(k) != y5.get(k)}
    print(json.dumps({"e5_sha256": E5, "y5_sha256": Y5, "symbols": len(keys),
                      "matching": len(keys) - len(delta), "differences": delta}, indent=2))


if __name__ == "__main__":
    main()
