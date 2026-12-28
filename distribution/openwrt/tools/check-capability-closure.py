#!/usr/bin/env python3
"""Distribution admission: kernel-module and runtime-package closure of a device image.

Checks the installed root filesystem tree (what the running system sees) against the device
profile's declared capabilities and the kernel cohort. Every finding refuses the image:

  1. every required module of the cohort features that the device's distribution features
     select (feature-map.json, the cohort's features artifact) is a module in the image
     or built into the kernel;
  2. every module and runtime package that a declared device capability needs
     ([capabilities.<name>] in the device profile) is present, i.e. a module in the image
     or built in, and an installed package;
  3. every module in the image has its modinfo dependencies in the image or built in;
  4. an image module that binds PCI devices (a pci: alias) has a declared PCI host
     controller present (pci_host_modules): a PCIe radio cannot enumerate without one;
  5. every module that a shipped script loads by name (modprobe/insmod) is present, unless
     a capability declares it optional (optional_modules); an absent optional module may
     only be loaded by a script that checks for it under /lib/modules first.

E5 candidate 3 (29 Nov 2026) passed every earlier admission yet shipped mt7915e without the
PCIe host module, and its radio supervisor required two heritage 5.4 modules that no 6.12
cohort provides. Prints a JSON report; exit 1 on any finding. Read-only.

  check-capability-closure.py --rootfs TREE --cohort DIR --product ROOT --device-profile P
"""
import argparse
import json
import re
import struct
import sys
import tomllib
from pathlib import Path

SCRIPT_DIRS = ['etc/init.d', 'etc/board.d', 'etc/uci-defaults', 'etc/hotplug.d', 'etc/rc.button',
               'etc/preinit', 'lib/preinit', 'lib/netifd', 'lib/functions', 'usr/libexec', 'usr/sbin',
               'usr/bin', 'sbin', 'bin', 'lib/upgrade']
LOAD = re.compile(r'(?:^|[\s;&|(`]|/s?bin/)(?:modprobe|insmod)\s+((?:-\S+\s+)*)([A-Za-z0-9_.\-/]+)')


def norm(name):
    return Path(name).name.removesuffix('.ko').replace('-', '_')


def modinfo(path):
    """The .modinfo section of an ELF64 little-endian kernel module, as key -> [values]."""
    b = path.read_bytes()
    if b[:4] != b'\x7fELF' or b[4] != 2 or b[5] != 1:
        raise ValueError(f'{path}: not an ELF64 little-endian module')
    shoff, = struct.unpack_from('<Q', b, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', b, 0x3a)
    sec = [struct.unpack_from('<IIQQQQIIQQ', b, shoff + i * shentsize) for i in range(shnum)]
    stroff = sec[shstrndx][4]
    out = {}
    for s in sec:
        name = b[stroff + s[0]:b.index(b'\0', stroff + s[0])].decode()
        if name == '.modinfo':
            for item in b[s[4]:s[4] + s[5]].split(b'\0'):
                if b'=' in item:
                    k, v = item.decode(errors='replace').split('=', 1)
                    out.setdefault(k, []).append(v)
    return out


def image_modules(tree):
    roots = sorted(p for p in (tree / 'lib/modules').glob('*') if p.is_dir()) if (tree / 'lib/modules').is_dir() else []
    if len(roots) != 1:
        raise SystemExit(f'expected one lib/modules/<release> directory, found {len(roots)}')
    root = roots[0]
    mods = {}
    for ko in sorted(root.rglob('*.ko')):
        info = modinfo(ko)
        mods[norm((info.get('name') or [ko.name])[0])] = {'path': str(ko.relative_to(tree)), 'info': info}
    builtin = set()
    bf = root / 'modules.builtin'
    if bf.is_file():
        builtin = {norm(l) for l in bf.read_text().split() if l.strip()}
    return root.name, mods, builtin


def installed_packages(tree):
    db = tree / 'lib/apk/db/installed'
    if not db.is_file():
        raise SystemExit('no apk database in the root filesystem tree (lib/apk/db/installed)')
    return {l[2:].strip() for l in db.read_text().splitlines() if l.startswith('P:')}


def script_loads(tree):
    loads = []
    for d in SCRIPT_DIRS:
        base = tree / d
        if not base.is_dir():
            continue
        for f in sorted(base.rglob('*')):
            if not f.is_file() or f.is_symlink():
                continue
            head = f.read_bytes()[:256]
            if not head.startswith(b'#!') or b'sh' not in head.split(b'\n', 1)[0]:
                continue
            for n, line in enumerate(f.read_text(errors='replace').splitlines(), 1):
                code = line.split('#', 1)[0] if not line.lstrip().startswith('#') else ''
                for m in LOAD.finditer(code):
                    name = m.group(2)
                    if name.startswith('$') or name in ('-r', '-a'):
                        continue
                    loads.append({'file': str(f.relative_to(tree)), 'line': n, 'module': norm(name)})
    return loads


def features_artifact(product, dev):
    """The cohort's features file, as its manifest names it (alpha-features.json in
    alpha.2, cellular-features.json in cellular.1)."""
    m = dev.get('kernel_cohort_manifest')
    if m:
        manifest = json.loads((product / m).read_text())
        name = manifest.get('assembly', {}).get('features-artifact')
        if name:
            return name
        if 'features.json' in manifest.get('artifacts', {}):
            return 'features.json'
        raise ValueError('declared cohort manifest has no feature artifact')
    # Legacy unmanifested invocation only; declared cohorts never guess a filename.
    return 'alpha-features.json'


def check(tree, cohort, product, profile):
    findings = []
    dev = tomllib.loads((product / profile).read_text())
    fmap = json.loads((product / 'distribution/openwrt/feature-map.json').read_text())['features']
    cfeat = json.loads((cohort / features_artifact(product, dev)).read_text())['features']
    release, mods, builtin = image_modules(tree)
    pkgs = installed_packages(tree)
    have = lambda m: m in mods or m in builtin
    report = {'kernel_release': release, 'image_modules': sorted(mods), 'builtin_count': len(builtin),
              'packages_installed': len(pkgs)}

    # 1. cohort feature closure for the selected distribution features
    cohort_req = []
    for f in dev.get('features', []):
        for cf in fmap.get(f, []):
            for m in (cfeat.get(cf) or {}).get('required-modules', []):
                cohort_req.append({'feature': f, 'cohort_feature': cf, 'module': norm(m['name']), 'present': have(norm(m['name']))})
                if not have(norm(m['name'])):
                    findings.append(f'{f} ({cf}): required module {m["name"]} not in the image or built in')
    report['cohort_feature_modules'] = cohort_req

    # 2. declared device capabilities
    caps = dev.get('capabilities', {})
    optional = set()
    report['capabilities'] = {}
    for name, c in sorted(caps.items()):
        r = {'modules': {}, 'packages': {}}
        for m in c.get('modules', []):
            r['modules'][m] = 'module' if norm(m) in mods else 'built-in' if norm(m) in builtin else 'missing'
            if r['modules'][m] == 'missing':
                findings.append(f'capability {name}: module {m} not in the image or built in')
        for p in c.get('packages', []):
            r['packages'][p] = p in pkgs
            if p not in pkgs:
                findings.append(f'capability {name}: package {p} not installed')
        optional |= {norm(m) for m in c.get('optional_modules', [])}
        r['optional_modules'] = c.get('optional_modules', [])
        report['capabilities'][name] = r
    if not caps:
        findings.append('device profile declares no capabilities')

    # 3. modinfo dependency closure
    for n, m in sorted(mods.items()):
        for dep in ','.join(m['info'].get('depends', [''])).split(','):
            if dep and not have(norm(dep)):
                findings.append(f'module {n} depends on {dep}, which is not in the image or built in')

    # 4. PCI host for PCI device drivers
    pci_hosts = [norm(h) for h in dev.get('pci_host_modules', [])]
    pci_drivers = sorted(n for n, m in mods.items() if any(a.startswith('pci:') for a in m['info'].get('alias', [])))
    report['pci_device_modules'] = pci_drivers
    report['pci_host_modules'] = {h: have(h) for h in pci_hosts}
    if pci_drivers and not any(have(h) for h in pci_hosts):
        findings.append(f'PCI device modules {", ".join(pci_drivers)} have no PCI host controller in the image '
                        f'(declared: {", ".join(pci_hosts) or "none"})')

    # 5. modules loaded by name from shipped scripts
    loads = script_loads(tree)
    for l in loads:
        l['present'] = have(l['module'])
        l['optional'] = l['module'] in optional
        l['guarded'] = 'lib/modules' in (tree / l['file']).read_text(errors='replace')
        if not l['present'] and not l['optional']:
            findings.append(f'{l["file"]}:{l["line"]} loads module {l["module"]}, which is not in the image or built in')
        elif not l['present'] and not l['guarded']:
            findings.append(f'{l["file"]}:{l["line"]} loads optional module {l["module"]} without a presence check '
                            '(an absent optional module must not stop the capability)')
    report['script_module_loads'] = loads
    return {**report, 'findings': findings, 'admitted': not findings}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--rootfs', type=Path, required=True, help='installed root filesystem tree')
    p.add_argument('--cohort', type=Path, required=True, help='kernel cohort release directory')
    p.add_argument('--product', type=Path, required=True, help='source root')
    p.add_argument('--device-profile', required=True, help='devices/<id>/distribution.toml, relative to --product')
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    r = check(a.rootfs, a.cohort, a.product, a.device_profile)
    text = json.dumps(r, indent=1) + '\n'
    (a.output.write_text(text) if a.output else sys.stdout.write(text))
    for f in r['findings']:
        print('FINDING: ' + f, file=sys.stderr)
    sys.exit(0 if r['admitted'] else 1)


if __name__ == '__main__':
    main()
