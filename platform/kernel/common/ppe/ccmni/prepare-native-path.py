#!/usr/bin/env python3
"""Add selectable native CCMNI terminal paths without the legacy receive ABI."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
CCMNI = 'drivers/misc/mediatek/ccmni/ccmni.c'
KCONFIG = 'drivers/misc/mediatek/ccmni/Kconfig'
HEADER = 'include/linux/mtk_ppe_mdma_path.h'


def transform(name, raw, path_source):
    text = raw.decode()
    if name == CCMNI:
        fragment = (BASE/'native-forward-path.inc').read_text()
        anchor = '#if defined(CONFIG_NETFILTER_XT_TARGET_FLOWOFFLOAD) && defined(CONFIG_MTK_TINYSYS_MEDMCU_SUPPORT)\nstatic int ccmni_fill_forward_path'
        if text.count(anchor) != 1: raise ValueError('CCMNI path origin differs')
        text = text.replace(anchor, '#if IS_ENABLED(CONFIG_MTK_PPE_MDMA)\n#include <linux/mtk_ppe_mdma_path.h>\n#endif\n\n'+fragment+'\n'+anchor, 1)
        anchor = '\t.ndo_fill_forward_path\t= ccmni_fill_forward_path,'
        if text.count(anchor) != 1: raise ValueError('CCMNI ops origin differs')
        original = '#if defined(CONFIG_NETFILTER_XT_TARGET_FLOWOFFLOAD) && defined(CONFIG_MTK_TINYSYS_MEDMCU_SUPPORT)\n'+anchor
        if text.count(original) != 1: raise ValueError('CCMNI legacy selection differs')
        text = text.replace(original, '#if IS_ENABLED(CONFIG_MTK_PPE_MDMA)\n\t.ndo_fill_forward_path = ccmni_native_fill_forward_path,\n#elif defined(CONFIG_NETFILTER_XT_TARGET_FLOWOFFLOAD) && defined(CONFIG_MTK_TINYSYS_MEDMCU_SUPPORT)\n'+anchor, 1)
    elif name == KCONFIG:
        text += (BASE/'Kconfig').read_text()
    elif name == path_source:
        anchor = '\tmemcpy(info->h_dest, ha, ETH_ALEN);\n'
        if text.count(anchor) != 1: raise ValueError('native nft entry context differs')
        guard = '''#if IS_ENABLED(CONFIG_MTK_PPE_MDMA)
	if (!mtk_ppe_mdma_stack_valid(stack, NF_FLOW_TABLE_ENCAP_MAX)) {
		info->indev = NULL;
		info->outdev = NULL;
		info->hw_outdev = NULL;
		return;
	}
#endif
'''
        text = text.replace(anchor, guard+anchor, 1)
        anchor = '\t\tcase DEV_PATH_BRIDGE:\n'
        if text.count(anchor) != 1: raise ValueError('native nft path context differs')
        # Software xmit policy and all encapsulation state stay native. This case
        # describes the last hop only; provider binding has separate authority.
        block = '''#if IS_ENABLED(CONFIG_MTK_PPE_MDMA)
		case DEV_PATH_MTK_MDMA:
			if (i != stack->num_paths - 1 ||
			    !mtk_ppe_mdma_path_valid(path)) {
				info->indev = NULL;
				info->outdev = NULL;
				info->hw_outdev = NULL;
				return;
			}
			info->indev = path->dev;
			if (!info->outdev)
				info->outdev = path->dev;
			info->hw_outdev = path->dev;
			return;
#endif
'''
        text = text.replace(anchor, block+anchor, 1)
        includes = text.index('#include ')
        end = text.index('\n', includes)+1
        text = text[:end]+'#if IS_ENABLED(CONFIG_MTK_PPE_MDMA)\n#include <linux/mtk_ppe_mdma_path.h>\n#endif\n'+text[end:]
    else:
        raise ValueError('unknown native path source')
    return text.encode()


def prepare(tree, soc):
    lock = json.loads((BASE/'source.lock.json').read_text()); selected = lock['sources'][soc]
    outputs = {}; used = {}
    for name, value in selected['read-only'].items():
        path = tree/name
        if any(p.is_symlink() for p in (path, *path.parents)) or sha(path.read_bytes()) != value:
            raise ValueError('native path unchanged context differs: '+name)
    for name, row in selected['files'].items():
        path = tree/name
        if any(p.is_symlink() for p in (path, *path.parents)): raise ValueError('source symlink')
        raw = path.read_bytes()
        origin = next((v for v in row['origins'] if sha(raw) == v['before']), None)
        if origin is None: raise ValueError('native path preimage differs: '+name)
        result = transform(name, raw, selected['nft-path-source'])
        if sha(result) != origin['after']: raise ValueError('native path output differs: '+name)
        outputs[name] = result
        used[name] = origin
    header = tree/HEADER
    if header.exists() or any(p.is_symlink() for p in (header, *header.parents)):
        raise ValueError('native path header exists or traverses a symlink')
    data = (BASE/'mtk_ppe_mdma_path.h').read_bytes()
    if sha(data) != lock['header-sha256']: raise ValueError('native path header differs')
    for name, raw in outputs.items(): (tree/name).write_bytes(raw)
    header.write_bytes(data)
    return {'version': 1, 'soc': soc, 'files': used, 'header': {HEADER: sha(data)},
            'read-only': selected['read-only'],
            'selection': 'CONFIG_MTK_PPE_MDMA, default disabled; excludes legacy HNAT/XT path',
            'net-device-ops-layout-unchanged': True, 'metadata-never-authorises-binding': True,
            'provider-enabled': False, 'ring-or-mmio-operation': False, 'hardware-qualified': False}

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--soc', required=True, choices=('mt6890','mt6990'))
    p.add_argument('--tree', type=Path, required=True)
    p.add_argument('--receipt', type=Path, required=True)
    a = p.parse_args()
    if a.receipt.exists(): raise ValueError('native path receipt exists')
    a.receipt.write_text(json.dumps(prepare(a.tree, a.soc), indent=2)+'\n')
