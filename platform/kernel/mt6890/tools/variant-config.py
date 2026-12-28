#!/usr/bin/env python3
"""Emit a board's initial Kconfig fragment or verify an effective kernel config."""
import argparse
import json
from pathlib import Path
import re
import sys

CONFIG = Path(__file__).resolve().parents[1] / "config"


def settings(path, *, strict):
    result = {}
    for n, line in enumerate(path.read_text().splitlines(), 1):
        assigned = re.fullmatch(r'(CONFIG_\w+)=(.+)', line)
        disabled = re.fullmatch(r'# (CONFIG_\w+) is not set', line)
        if assigned:
            key, value = assigned.groups()
        elif disabled:
            key, value = disabled[1], 'n'
        elif strict and line.strip() and not line.startswith('# '):
            raise ValueError(f'{path}:{n}: invalid configuration line')
        else:
            continue
        if key in result:
            raise ValueError(f'{path}:{n}: repeated {key}')
        result[key] = value
    return result


def check_med(variant, config):
    # The kernel build does not contain the resident payload. Check the
    # qualified pairing and, where known, its fixed startup index.
    profile = json.loads((CONFIG / 'med-firmware.json').read_text()).get(variant)
    if not profile:
        raise ValueError(f'{variant}: no resident MED profile')
    shrink = config.get('CONFIG_MTK_ECCCI_DPMAIF_SHRINK_MEM_FEATURE')
    entries = {'y': 8192, 'n': 16384}.get(shrink)
    index = profile['initial_write_index']
    if (not entries or entries != profile['bat_fbat_entries'] or
            (index is not None and not 0 <= index < entries)):
        raise ValueError(f"{profile['resident']}: need {profile['bat_fbat_entries']} BAT/FBAT "
                         f"entries (initial index {index}), got {entries or 'unknown'} "
                         f"(CONFIG_MTK_ECCCI_DPMAIF_SHRINK_MEM_FEATURE={shrink})")
    if config.get('CONFIG_MTK_MEDMCU_LK_RESERVED') != ('y' if profile['lk_reserved'] else 'n'):
        raise ValueError(f"{profile['resident']}: incompatible MED LK reservation")
    return entries


def main():
    variants = json.loads((CONFIG / 'variants.json').read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('variant', choices=variants)
    switches = json.loads((CONFIG / 'switching.json').read_text())
    parser.add_argument('--switching', choices=switches, help='explicit switch implementation override for a qualification candidate')
    parser.add_argument('--check', type=Path, metavar='EFFECTIVE_CONFIG')
    args = parser.parse_args()
    expected = {}
    fragments = list(variants[args.variant])
    if args.switching:
        selected = [f for f in fragments if f in switches.values()]
        if len(selected) != 1: raise ValueError('variant must declare exactly one switch fragment')
        fragments[fragments.index(selected[0])] = switches[args.switching]
    for fragment in fragments:
        for key, value in settings(CONFIG / fragment, strict=True).items():
            if key in expected:
                raise ValueError(f'{fragment}: two fragments claim {key}')
            expected[key] = value
    check_med(args.variant, expected)
    if args.check is None:
        for key, value in expected.items():
            print(f'# {key} is not set' if value == 'n' else f'{key}={value}')
        return
    actual = settings(args.check, strict=False)
    entries = check_med(args.variant, actual)
    # Kconfig omits invisible descendants of a disabled parent entirely.
    # Absence means n only for an explicit disabled selection, never y or m.
    errors = [f'{key}: expected {value}, got {actual.get(key, "absent")}'
              for key, value in expected.items() if actual.get(key, 'n') != value]
    if errors:
        raise ValueError('\n'.join(errors))
    print(f'{args.variant}: {len(expected)} declared selections verified, MED BAT/FBAT {entries} entries')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
