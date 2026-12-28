#!/usr/bin/env python3
"""check-capability-closure.py against synthetic image trees (minimal ELF64 modules).

The complete tree is admitted; each defect class found on E5 candidate 3 (29 Nov 2026) and
each other rule refuses: missing PCIe host, missing capability package, missing cohort
feature module, unmet modinfo dependency, unguarded load of an absent optional module,
load of an undeclared absent module."""
import json
import runpy
import shutil
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
tool = runpy.run_path(str(ROOT / 'distribution/openwrt/tools/check-capability-closure.py'), run_name='x')
n = 0


def ok(cond, name, detail=''):
    global n
    n += 1
    if not cond:
        sys.exit(f'FAIL {name}: {detail}')


def elf_module(info):
    """Minimal ELF64 LE relocatable with a .modinfo section (what the checker reads)."""
    modinfo = b''.join(f'{k}={v}'.encode() + b'\0' for k, v in info)
    shstr = b'\0.modinfo\0.shstrtab\0'
    data_off = 64
    shstr_off = data_off + len(modinfo)
    sh_off = (shstr_off + len(shstr) + 7) & ~7
    hdr = b'\x7fELF' + bytes([2, 1, 1, 0]) + b'\0' * 8
    hdr += struct.pack('<HHIQQQIHHHHHH', 1, 183, 1, 0, 0, sh_off, 0, 64, 0, 0, 64, 3, 2)
    body = hdr + modinfo + shstr
    body += b'\0' * (sh_off - len(body))
    null = struct.pack('<IIQQQQIIQQ', 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    mi = struct.pack('<IIQQQQIIQQ', 1, 1, 0, 0, data_off, len(modinfo), 0, 0, 1, 0)
    st = struct.pack('<IIQQQQIIQQ', 10, 3, 0, 0, shstr_off, len(shstr), 0, 0, 1, 0)
    return body + null + mi + st


MODS = {
    'pcie-mediatek-colgin': [('name', 'pcie_mediatek_colgin'), ('depends', '')],
    'cfg80211': [('name', 'cfg80211'), ('depends', '')],
    'mac80211': [('name', 'mac80211'), ('depends', 'cfg80211')],
    'mt76': [('name', 'mt76'), ('depends', 'mac80211')],
    'mt76-connac-lib': [('name', 'mt76_connac_lib'), ('depends', 'mt76')],
    'mt7915e': [('name', 'mt7915e'), ('depends', 'mt76,mt76_connac_lib,mac80211,cfg80211'),
                ('alias', 'pci:v000014C3d00007915sv*sd*bc*sc*i*')],
    'gpio-button-hotplug': [('name', 'gpio_button_hotplug'), ('depends', '')],
}
# The complete image installs every runtime package the device profile's capabilities declare.
import tomllib as _toml
PKGS = sorted({p for c in _toml.loads((ROOT / 'devices/e5-250ma/distribution.toml').read_text())['capabilities'].values()
               for p in c.get('packages', [])})
GUARDED = '''#!/bin/sh
ppe=1
for m in nat46 hw_nat; do [ -n "$(find "/lib/modules/$(uname -r)" -name "$m.ko")" ] || ppe=; done
if [ -n "$ppe" ]; then
	modprobe nat46 && modprobe hw_nat || exit 1
fi
'''
UNGUARDED = '#!/bin/sh\nmodprobe nat46 && modprobe hw_nat || { echo refused; exit 1; }\n'


def build(d, drop_mod=None, drop_pkg=None, run=GUARDED, extra_script=None, mods=None, packages=PKGS):
    t = d / 'tree'
    if t.exists():
        shutil.rmtree(t)
    km = t / 'lib/modules/6.12.112'
    km.mkdir(parents=True)
    for f, info in (mods or MODS).items():
        if f != drop_mod:
            (km / f'{f}.ko').write_bytes(elf_module(info))
    (km / 'modules.builtin').write_text('kernel/drivers/net/ethernet/mediatek/mtk_eth.ko\nkernel/drivers/hwmon/pwm-fan.ko\n')
    db = t / 'lib/apk/db/installed'
    db.parent.mkdir(parents=True)
    db.write_text(''.join(f'P:{p}\nV:1\n\n' for p in packages if p != drop_pkg))
    r = t / 'usr/libexec/e5-radio/run'
    r.parent.mkdir(parents=True)
    r.write_text(run)
    if extra_script:
        (t / 'etc/init.d').mkdir(parents=True)
        (t / 'etc/init.d/extra').write_text(extra_script)
    return t


with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    cohort = d / 'cohort'
    cohort.mkdir()
    import tomllib
    fname = tool['features_artifact'](ROOT, tomllib.loads((ROOT / 'devices/e5-250ma/distribution.toml').read_text()))
    declared = tool['features_artifact'](ROOT, {'kernel_cohort_manifest': 'platform/kernel/mt6990/cohorts/er701-integrated-1.json'})
    ok(declared == 'features.json', 'cohort artifact contract chooses its declared features file', declared)
    (cohort / fname).write_text(json.dumps({'features': {
        'wireless-stack': {'required-modules': [{'name': 'cfg80211'}, {'name': 'mac80211'}]},
        'wireless-mt7915': {'required-modules': [{'name': n} for n in ('cfg80211', 'mac80211', 'mt76', 'mt76_connac_lib', 'mt7915e')]},
        'buttons-gpio': {'required-modules': [{'name': 'gpio_button_hotplug'}]}}}))

    def run(tree):
        return tool['check'](tree, cohort, ROOT, 'devices/e5-250ma/distribution.toml')

    r = run(build(d))
    ok(r['admitted'], 'complete image admitted', r['findings'])
    ok(r['pci_device_modules'] == ['mt7915e'] and r['pci_host_modules'] == {'pcie_mediatek_colgin': True}, 'PCI device and host identified', r)

    r = run(build(d, drop_mod='pcie-mediatek-colgin', drop_pkg='kmod-intree-pcie-mediatek-colgin'))
    ok(not r['admitted'] and any('no PCI host controller' in f for f in r['findings']), 'missing PCIe host refused (candidate 3)', r['findings'])

    r = run(build(d, run=UNGUARDED))
    ok(not r['admitted'] and any('optional module nat46 without a presence check' in f for f in r['findings']),
       'unguarded absent optional module refused (candidate 3 radio supervisor)', r['findings'])

    r = run(build(d, run='#!/bin/sh\nmodprobe hw_nat\n', extra_script='#!/bin/sh\n/sbin/modprobe ccci_extra\n'))
    ok(any('loads module ccci_extra' in f for f in r['findings']), 'undeclared absent module load refused', r['findings'])

    r = run(build(d, drop_pkg='mt7915-firmware'))
    ok(r['findings'] == ['capability wifi: package mt7915-firmware not installed'], 'missing capability package refused', r['findings'])

    r = run(build(d, drop_mod='gpio-button-hotplug'))
    ok(any('buttons-gpio (buttons-gpio): required module gpio_button_hotplug' in f for f in r['findings']),
       'missing cohort feature module refused', r['findings'])

    m = dict(MODS)
    m['mt76'] = [('name', 'mt76'), ('depends', 'mac80211,page_pool_extra')]
    r = run(build(d, mods=m))
    ok(r['findings'] == ['module mt76 depends on page_pool_extra, which is not in the image or built in'],
       'unmet modinfo dependency refused', r['findings'])

    r = run(build(d, run='#!/bin/sh\n# modprobe nat46 (comment only)\nmodprobe pwm-fan\n'))
    ok(r['admitted'] and r['script_module_loads'][0]['module'] == 'pwm_fan', 'comments ignored; built-in load accepted', r)

    r = run(build(d, drop_mod='mac80211'))
    ok(any('required module mac80211 ' in f for f in r['findings']), 'MT7915 still requires mac80211', r['findings'])

    # Use the real profile and cohort. A compiled module need not be shipped
    # when the selected driver and its dependencies do not require it.
    profile = 'devices/er701/distribution.toml'
    dev = tomllib.loads((ROOT / profile).read_text())
    features = json.loads((ROOT / dev['kernel_cohort_manifest']).read_text())['features']
    (cohort / tool['features_artifact'](ROOT, dev)).write_text(json.dumps(features))
    caps = dev['capabilities'].values()
    packages = {p for c in caps for p in c['packages']}
    mods = {m: [('name', m)] for c in caps for m in c['modules']}
    mods['8189es'].append(('depends', 'cfg80211'))
    tree = build(d, mods=mods, packages=packages, run='#!/bin/sh\n')
    r = tool['check'](tree, cohort, ROOT, profile)
    ok(r['admitted'] and 'mac80211' not in r['image_modules'], 'RTL8189ES needs only cfg80211', r['findings'])
    next(tree.rglob('cfg80211.ko')).unlink()
    r = tool['check'](tree, cohort, ROOT, profile)
    ok(any('required module cfg80211 ' in f for f in r['findings']), 'RTL8189ES still requires cfg80211', r['findings'])

print(json.dumps({'passed': True, 'checks': n}))
