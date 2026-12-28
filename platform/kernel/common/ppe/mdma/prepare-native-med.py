#!/usr/bin/env python3
"""Wire one native MED owner without changing legacy feature selections."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
PPE = BASE.parent
MED = 'drivers/misc/mediatek/medmcu/rv33/medmcu_helper.c'
CCMNI = 'drivers/misc/mediatek/ccmni/ccmni.c'
DPMAIF = 'drivers/misc/mediatek/eccci/hif/ccci_hif_dpmaif.c'
KCONFIG = 'drivers/misc/mediatek/medmcu/Kconfig'
HEADER = 'include/linux/mtk_ppe_med.h'
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def replace_one(text, before, after):
    if text.count(before) != 1:
        raise ValueError('native MED source anchor differs')
    return text.replace(before, after, 1)


def transform(name, raw):
    text = raw.decode()
    if name == MED:
        text = replace_one(text, 'static bool driver_init_done;\n',
                           'static bool driver_init_done;\n\n' + (BASE / 'native-med-owner.inc').read_text() + '\n')
        text = replace_one(text, '\tdriver_init_done = true;\n',
                           '\tdriver_init_done = true;\n#if IS_ENABLED(CONFIG_MTK_PPE_NATIVE_MED)\n\tnative_med_owner_init();\n#endif\n')
    elif name == CCMNI:
        text = replace_one(text, 'static const struct net_device_ops ccmni_netdev_ops = {',
                           (PPE / 'ccmni/native-endpoint-owner.inc').read_text() + '\nstatic const struct net_device_ops ccmni_netdev_ops = {')
        # The existing MT6990 fallback mapping is unnecessary with this owner.
        body = '\tCCMNI_INF_MSG(0, "%s: init med_base\\n", __func__);\n\tmed_base = ioremap(MTK_MED_BASE, MTK_FE_RANGE);\n'
        anchor = text.index(body)
        start = text.rfind('#if ', 0, anchor)
        guard = text[start:anchor]
        if guard not in (
                '#if defined(CONFIG_MTK_TINYSYS_MEDMCU_SUPPORT)\n',
                '#if defined(CONFIG_NETFILTER_XT_TARGET_FLOWOFFLOAD) && defined(CONFIG_MTK_TINYSYS_MEDMCU_SUPPORT)\n'):
            raise ValueError('legacy CCMNI mapping guard differs')
        text = text[:start] + guard.rstrip('\n') + ' && !IS_ENABLED(CONFIG_MTK_PPE_NATIVE_MED)\n' + text[anchor:]
    elif name == DPMAIF:
        start = text.index('static int dpmaif_send_med_skb_to_net(')
        end = text.index('\n}\n', start) + 3
        body = text[start:end]
        before = '#if defined(_DPMAIF_MED_SUPPORT_)\n#if defined(CONFIG_HW_NAT)\n'
        if body.count(before) != 2:
            raise ValueError('MED packet/drop consumer anchors differ')
        for drop in ('true', 'false'):
            after = '#if defined(_DPMAIF_MED_SUPPORT_)\n#if IS_ENABLED(CONFIG_MTK_PPE_NATIVE_MED)\n\t{\n\t\tstruct mtk_ppe_med_hint hint;\n\t\tmtk_ppe_med_consume(' + drop + ', &hint);\n\t}\n#elif defined(CONFIG_HW_NAT)\n'
            body = body.replace(before, after, 1)
        # Preserve legacy code, while avoiding its unused variable with HNAT off.
        declaration = ('\tint ppe_result = 1; /* No hook retains software RX ownership. */\n'
                       if '/* No hook retains software RX ownership. */' in body
                       else '\tint ppe_result = 0;\n')
        if '#if defined(CONFIG_HW_NAT)\n\tint ppe_result =' not in body:
            body = replace_one(body, declaration, '#if defined(CONFIG_HW_NAT)\n' + declaration + '#endif\n')
        text = text[:start] + body + text[end:]
        point = text.index('#include ')
        text = text[:point] + '#include <linux/mtk_ppe_med.h>\n' + text[point:]
    elif name == KCONFIG:
        text += (BASE / 'Kconfig.native-med').read_text()
    else:
        raise ValueError('unknown native MED source')
    return text.encode()


def prepare(tree, soc):
    lock = json.loads((BASE / 'med-owner-source.lock.json').read_text())
    row = lock['native'][soc]
    for name, value in lock['owned'].items():
        if sha((PPE / name).read_bytes()) != value:
            raise ValueError('owned MED source differs: ' + name)
    for name, value in row['read-only'].items():
        path = tree / name
        if any(p.is_symlink() for p in (path, *path.parents)) or sha(path.read_bytes()) != value:
            raise ValueError('native MED context differs: ' + name)
    variants = []
    for variant in row['variants']:
        for name in variant['files']:
            path = tree / name
            if any(p.is_symlink() for p in (path, *path.parents)):
                raise ValueError('native MED target is a symlink')
        if all(sha((tree / n).read_bytes()) == r['before'] for n, r in variant['files'].items()):
            variants.append(variant)
    if len(variants) != 1:
        raise ValueError('native MED source bundle differs or is ambiguous')
    variant = variants[0]; outputs = {}; files = {}
    for name, hashes in variant['files'].items():
        path = tree / name
        if any(p.is_symlink() for p in (path, *path.parents)):
            raise ValueError('native MED target is a symlink')
        result = transform(name, path.read_bytes())
        if sha(result) != hashes['after']:
            raise ValueError('native MED transformed source differs: ' + name)
        outputs[path] = result; files[name] = hashes
    path = tree / HEADER
    if path.exists() or any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('MED public header target exists or is a symlink')
    outputs[path] = (BASE / 'mtk_ppe_med.h').read_bytes()
    for path, data in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return {'version': 1, 'contract': lock['contract'], 'soc': soc,
            'source-variant': variant['id'], 'files': files, 'owned': lock['owned'],
            'ring-owner': 'existing built-in MED driver; DPMAIF consumes once per frame/drop',
            'new-mapping': False, 'legacy-owners-mutually-excluded-by-kconfig': True,
            'active-provider': False, 'hardware-qualified': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tree', type=Path, required=True)
    parser.add_argument('--soc', choices=('mt6890', 'mt6990'), required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    args = parser.parse_args()
    if args.receipt.exists():
        raise ValueError('native MED receipt already exists')
    args.receipt.write_text(json.dumps(prepare(args.tree, args.soc), indent=2) + '\n')
