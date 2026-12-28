#!/usr/bin/env python3
"""Match native MT6880/MT6890 non-removable MMC runtime regulator ownership.

An ordered stage over the existing native MMC source, not a replacement driver.
MT6990 and frozen source locks are not changed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

BASE = Path(__file__).resolve().parent
ONCE = runpy.run_path(str(BASE/'prepare.py'))['once']
NAME = 'drivers/mmc/host/mtk-sd.c'
BINDING = 'Documentation/devicetree/bindings/mmc/mtk-sd.yaml'


def transform_binding(raw):
    return ONCE(raw.decode(),
        '      declared, the native driver holds this regulator request for the host\n'
        '      lifetime. It must be paired with dvfsrc-vcore-supply. New frequency-scaling\n',
        '      declared, the native driver owns this request while the controller is active.\n'
        '      Qualified MT6880/MT6890 non-removable hosts release/reacquire it through\n'
        '      runtime PM; other profiles retain it until teardown. It must be paired\n'
        '      with dvfsrc-vcore-supply. New frequency-scaling\n').encode()


def transform(raw):
    text = raw.decode()
    text = ONCE(text, '\tbool needs_top_base;\n', '\tbool needs_top_base;\n\tbool runtime_vcore;\n')
    text = ONCE(text, 'struct msdc_host {\n\tstruct device *dev;\n',
                'struct msdc_host {\n\tstruct device *dev;\n\tstruct regulator *runtime_vcore;\n\tu32 runtime_vcore_uv;\n')
    # Only the descriptor already shared by native MT6880 and MT6890 aliases.
    begin = text.index('static const struct mtk_mmc_compatible mt6880_compat = {')
    end = text.index('\n};', begin)
    descriptor = ONCE(text[begin:end], '\t.needs_top_base = true,',
                      '\t.needs_top_base = true,\n\t.runtime_vcore = true,')
    text = text[:begin]+descriptor+text[end:]
    text = ONCE(text, 'static int msdc_request_vcore(struct device *dev)',
                'static int msdc_request_vcore(struct device *dev, struct msdc_host *host)')
    anchor = '\t/* Registered before clock acquisition: normal driver stop precedes devres. */'
    text = ONCE(text, anchor, '''\tif (host->dev_comp->runtime_vcore &&
\t    (mmc_from_priv(host)->caps & MMC_CAP_NONREMOVABLE)) {
\t\thost->runtime_vcore = vcore;
\t\thost->runtime_vcore_uv = required;
\t}
'''+anchor)
    text = ONCE(text, '\tret = msdc_request_vcore(&pdev->dev);',
                '\tret = msdc_request_vcore(&pdev->dev, host);')
    begin = text.index('static int __maybe_unused msdc_runtime_suspend(')
    end = text.index('\n}\n', begin)+3
    suspend = ONCE(text[begin:end], '\tmsdc_gate_clock(host);',
                   '\tmsdc_gate_clock(host);\n\tif (host->runtime_vcore)\n\t\tmsdc_release_vcore(host->runtime_vcore);')
    text = text[:begin]+suspend+text[end:]
    begin = text.index('static int __maybe_unused msdc_runtime_resume(')
    end = text.index('\n}\n', begin)+3
    resume = ONCE(text[begin:end], '\tret = msdc_ungate_clock(host);', '''\tif (host->runtime_vcore) {
\t\tret = regulator_set_voltage(host->runtime_vcore,
\t\t\t\t\t    host->runtime_vcore_uv, INT_MAX);
\t\tif (ret)
\t\t\treturn ret;
\t}
\t/* Ungate can fail with clocks partially enabled. Keep the voltage vote
\t * on that error; only a confirmed gate or normal teardown may drop it.
\t */
\tret = msdc_ungate_clock(host);''')
    return (text[:begin]+resume+text[end:]).encode()


def prepare(tree, receipt):
    if receipt.exists():
        raise ValueError('preserve prior runtime-vcore evidence')
    lock = json.loads((BASE/'runtime-vcore.lock.json').read_text())
    path = tree/NAME
    if any(p.is_symlink() for p in [path, *path.parents]):
        raise ValueError('MMC source symlink')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != lock['before']:
        raise ValueError('native MMC runtime preimage differs')
    output = transform(raw)
    if hashlib.sha256(output).hexdigest() != lock['after']:
        raise ValueError('native MMC runtime postimage differs')
    binding = tree/BINDING
    if any(p.is_symlink() for p in [binding, *binding.parents]):
        raise ValueError('MMC binding symlink')
    original_binding = binding.read_bytes()
    if hashlib.sha256(original_binding).hexdigest() != lock['binding']['before']:
        raise ValueError('native MMC runtime binding preimage differs')
    output_binding = transform_binding(original_binding)
    if hashlib.sha256(output_binding).hexdigest() != lock['binding']['after']:
        raise ValueError('native MMC runtime binding postimage differs')
    # Preflight both files before changing either.
    path.write_bytes(output)
    binding.write_bytes(output_binding)
    receipt.write_text(json.dumps({'version':1, 'source':NAME, **lock,
        'scope':'Native descriptor and declared supply; non-removable MMC only',
        'clock-error-policy':'retain voltage while clock-off is unconfirmed',
        'MT6990-changed':False,'frozen-cohorts-changed':False,
        'hardware-qualified':False}, indent=2)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree', type=Path, required=True)
    p.add_argument('--receipt', type=Path, required=True)
    a = p.parse_args()
    prepare(a.tree, a.receipt)
