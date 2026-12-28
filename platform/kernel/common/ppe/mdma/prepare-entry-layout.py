#!/usr/bin/env python3
"""Create a private native compiler oracle from pinned real FOE declarations."""
import argparse
import hashlib
import json
from pathlib import Path

base = Path(__file__).resolve().parent

def prepare(tree, reference, soc, receipt):
    lock_raw = (base / 'entry-layout.lock.json').read_bytes()
    lock = json.loads(lock_raw)
    row = lock['private-reference']
    raw = (reference / row['file']).read_bytes()
    if hashlib.sha256(raw).hexdigest() != row['sha256']:
        raise ValueError('private FOE declaration source differs')
    text = raw.decode()
    start = text.index('#if defined(CONFIG_HNAT_V2)', text.index('struct MDMA_txdmad'))
    declarations = text[start:text.index('struct ps_entry', start)]
    if hashlib.sha256(declarations.encode()).hexdigest() != row['declarations-sha256']:
        raise ValueError('private FOE declaration boundary differs')
    header = (base / 'mtk_ppe_mdma_entry.h').read_bytes()
    if hashlib.sha256(header).hexdigest() != lock['owned-header-sha256']:
        raise ValueError('owned entry formatter differs')
    fmt = {'mt6890': 1, 'mt6990': 2}[soc]
    probe = '#include <linux/types.h>\n#include <linux/stddef.h>\n#include <linux/mtk_ppe_mdma_entry.h>\ntypedef u32 uint32_t;\n#define CONFIG_HNAT_V'+str(fmt)+' 1\n'+declarations+r'''
static_assert(sizeof(struct foe_entry) == 96);
static_assert(__alignof__(struct foe_entry) == 4);
static_assert(sizeof(struct mtk_ppe_mdma_tx_words) == 8);
static_assert(offsetof(struct mtk_ppe_mdma_tx_words, minfo) == 4);
static_assert(offsetof(struct mtk_ppe_mdma_tx_words, winfo) == 6);
static_assert(offsetof(struct _ipv4_hnapt, info_blk2) == 16);
static_assert(offsetof(struct _ipv4_hnapt, minfo) == 64);
static_assert(offsetof(struct _ipv4_hnapt, winfo) == 66);
static_assert(offsetof(struct _ipv6_5t_route, info_blk2) == 56);
static_assert(offsetof(struct _ipv6_5t_route, minfo) == 80);
static_assert(offsetof(struct _ipv6_5t_route, winfo) == 82);
const struct bf_info_blk1 sc_foe_field_masks[] __used
__section(".sc_ppe_fields") = {{.pkt_type=MAXTYPE}, {.state=3}};
int sc_ppe_mdma_entry_probe(void *entry, size_t bytes, int channel);
int sc_ppe_mdma_entry_probe(void *entry, size_t bytes, int channel)
{
	return mtk_ppe_mdma_patch_staging_entry(FORMAT, entry, bytes, 0, channel, 0);
}
'''
    probe = probe.replace('MAXTYPE', '7' if fmt == 1 else '31').replace('FORMAT', str(fmt)).encode()
    outputs = {'include/linux/mtk_ppe_mdma_entry.h': header,
               'drivers/net/sc_ppe_mdma_entry_probe.c': probe}
    for name in outputs:
        path = tree / name
        if path.exists() or any(p.is_symlink() for p in (path, *path.parents)):
            raise ValueError('entry layout destination exists or redirects')
    if receipt.exists():
        raise ValueError('entry layout receipt exists')
    for name, value in outputs.items():
        (tree / name).write_bytes(value)
    receipt.write_text(json.dumps({'version': 1, 'soc': soc, 'format': fmt,
        'lock-sha256': hashlib.sha256(lock_raw).hexdigest(),
        'source-header-sha256': row['sha256'], 'declarations-sha256': row['declarations-sha256'],
        'owned-header-sha256': lock['owned-header-sha256'],
        'private-probe-sha256': hashlib.sha256(probe).hexdigest(),
        'private-source-exported-in-release': False,
        'expected-native-type-mask': (7 << 25) if fmt == 1 else (31 << 23),
        'expected-native-state-mask': 3 << 28,
        'hardware-qualified': False, 'deployment-authorised': False}, indent=2) + '\n')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--soc', choices=('mt6890', 'mt6990'), required=True)
    for name in ('tree', 'reference', 'receipt'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    prepare(args.tree, args.reference, args.soc, args.receipt)
