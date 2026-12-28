#!/usr/bin/env python3
"""Bring the sealed 28 Nov MT6990 native PPE/MED material in a prepared kernel tree up to
the repository's current, locked implementation. Shared by the ER701 diagnostic kernel
build (devices/er701/tools/update-native-ppe-diagnostic.py) and the integrated.2 source
composition (prepare-integrated-source-v2.py).

The private kit holds only the prepared mt6990-native-ppe-source-v1 tree (source job at
5c5461d6); the clean mt6990-common-source-v1 input is not available, so the current
prepare scripts cannot be rerun from their preimages (issue #5, 8 Dec 2026). This module
replaces exactly the material that changed since then:

* MED owner include (medmcu_helper.c): the sealed tree embeds the owner include from
  818c9095 (or 3059493e); it is replaced by the current include (SSR1 bank correction and
  slot return, b2212668). The result must equal the MED lock's postimage.
* files the PPE prepare scripts copy verbatim (core flow/frontend/hardware, the Ethernet
  host and its adapter include): each must equal its 5c5461d6 version and is replaced by
  the current version, which must match the current source locks;
* the Kconfig block that prepare-native-eth.py appends: replaced as a whole, with the base
  file checked against the current lock's prepared context;
* mtk_eth_soc.c: the three hook edits that differ between the 5c5461d6 and current
  transforms (pause in clock disable and hardware init, resume in open), applied to the
  old postimage; the result must equal the current lock's postimage hash.

Every check runs before any file is written. Fails closed. Historical blobs come from the
repository by commit (--git).
"""
import hashlib
import json
import runpy
import subprocess
from pathlib import Path

OLD = '5c5461d6'
MED_KNOWN = {'db523701ee5b7704a61b54a92b151e2bf2a230d980e54bb23ee0545e1c4091b6': '818c9095',
             'bc25c7afc5cdd10a8347fefd313afa88dd94e08e0fc71165f9ed4571d829508a': '3059493e'}
sha = lambda raw: hashlib.sha256(raw).hexdigest()

# Tree path -> repository path (relative to platform/kernel/common/ppe).
COPIED = {
    'include/linux/mtk_ppe_ipv4.h': 'core/mtk_ppe_ipv4.h',
    'drivers/net/mediatek-ppe/mtk_ppe_native_hw.c': 'core/mtk_ppe_native_hw.c',
    'drivers/net/mediatek-ppe/mtk_ppe_native_hw.h': 'core/mtk_ppe_native_hw.h',
    'drivers/net/mediatek-ppe/mtk_ppe_native_flow.c': 'core/mtk_ppe_native_flow.c',
    'drivers/net/mediatek-ppe/mtk_ppe_native_flow.h': 'core/mtk_ppe_native_flow.h',
    'drivers/net/mediatek-ppe/mtk_ppe_native_ft.c': 'core/mtk_ppe_native_ft.c',
    'drivers/net/mediatek-ppe/mtk_ppe_native_ft.h': 'core/mtk_ppe_native_ft.h',
    'include/linux/mtk_ppe_native_eth.h': 'host/mtk_ppe_native_eth.h',
    'drivers/net/mediatek-ppe/mtk_ppe_native_eth.c': 'host/mtk_ppe_native_eth.c',
    'drivers/net/ethernet/mediatek/sc_native_ethernet.inc': 'host/native-ethernet-adapter.inc',
}
# Current lock entry that pins each repository file.
LOCKS = {'core/mtk_ppe_ipv4.h': ('core/ipv4-source.lock.json', 'mtk_ppe_ipv4.h'),
         'core/mtk_ppe_native_hw.c': ('core/ipv4-source.lock.json', 'mtk_ppe_native_hw.c'),
         'core/mtk_ppe_native_hw.h': ('core/ipv4-source.lock.json', 'mtk_ppe_native_hw.h'),
         'core/mtk_ppe_native_flow.c': ('core/native-flow-source.lock.json', 'mtk_ppe_native_flow.c'),
         'core/mtk_ppe_native_flow.h': ('core/native-flow-source.lock.json', 'mtk_ppe_native_flow.h'),
         'core/mtk_ppe_native_ft.c': ('core/native-ft-source.lock.json', 'mtk_ppe_native_ft.c'),
         'core/mtk_ppe_native_ft.h': ('core/native-ft-source.lock.json', 'mtk_ppe_native_ft.h'),
         'host/mtk_ppe_native_eth.h': ('host/native-eth-source.lock.json', 'host/mtk_ppe_native_eth.h'),
         'host/mtk_ppe_native_eth.c': ('host/native-eth-source.lock.json', 'host/mtk_ppe_native_eth.c'),
         'host/native-ethernet-adapter.inc': ('host/native-eth-source.lock.json', 'host/native-ethernet-adapter.inc')}
ETH = 'drivers/net/ethernet/mediatek/mtk_eth_soc.c'
KCONFIG = 'drivers/net/mediatek-ppe/Kconfig'
MED = 'drivers/misc/mediatek/medmcu/rv33/medmcu_helper.c'


def git_blob(git, commit, path):
    return subprocess.run(['git', '-C', str(git), 'show', commit + ':platform/kernel/common/ppe/' + path],
                          check=True, capture_output=True).stdout


def safe(tree, name):
    path = tree / name
    if any(p.is_symlink() for p in (path, *path.parents)) or not path.is_file():
        raise SystemExit('STOP: tree file missing or a symlink: ' + name)
    return path


def plan_med(tree, ppe, git):
    """Return ({path: bytes}, receipt) for the MED owner include update."""
    olds = [git_blob(git, c, 'mdma/native-med-owner.inc') for c in MED_KNOWN.values()]
    for o in olds:
        if sha(o) not in MED_KNOWN:
            raise SystemExit('STOP: historical MED owner include differs')
    lock = json.loads((ppe / 'mdma/med-owner-source.lock.json').read_text())
    new = (ppe / 'mdma/native-med-owner.inc').read_bytes()
    if sha(new) != lock['owned']['mdma/native-med-owner.inc']:
        raise SystemExit('STOP: branch MED owner include differs from its lock')
    want = [v for v in lock['native']['mt6990']['variants']][0]['files'][MED]['after']
    path = safe(tree, MED)
    data = path.read_bytes()
    found = [o for o in olds if data.count(o) == 1]
    if len(found) == 1:
        after = data.replace(found[0], new, 1)
        replaced = MED_KNOWN[sha(found[0])]
    elif not found and data.count(new) == 1:
        after, replaced = data, None
    else:
        raise SystemExit('STOP: medmcu_helper.c does not embed exactly one known owner include')
    if sha(after) != want:
        raise SystemExit('STOP: updated medmcu_helper.c is not the current MED postimage')
    receipt = {'file': MED, 'before': sha(data), 'after': sha(after), 'replaced-include-from': replaced,
               'owner-include': sha(new)}
    return ({path: after} if after != data else {}), receipt


def plan_ppe(tree, ppe, git, med_after=None):
    """Return ({path: bytes}, receipt) for the native PPE update. med_after, when given,
    is the MED file content after plan_med (not yet written)."""
    lock = lambda name: json.loads((ppe / name).read_text())
    eth_lock = lock('host/native-eth-source.lock.json')
    outputs, receipt = {}, {'copied': {}}
    for name, source in COPIED.items():
        path = safe(tree, name)
        new = (ppe / source).read_bytes()
        lock_file, key = LOCKS[source]
        if sha(new) != lock(lock_file)['owned'][key]:
            raise SystemExit('STOP: branch file differs from its lock: ' + source)
        current = path.read_bytes()
        if current == new:
            receipt['copied'][name] = {'already-current': sha(new)}
            continue
        if current != git_blob(git, OLD, source):
            raise SystemExit('STOP: sealed file is not the ' + OLD + ' version: ' + name)
        outputs[path] = new
        receipt['copied'][name] = {'before': sha(current), 'after': sha(new)}

    # The appended Kconfig block, replaced whole.
    path = safe(tree, KCONFIG)
    text = path.read_bytes()
    old_k, new_k = git_blob(git, OLD, 'host/Kconfig.native-eth'), (ppe / 'host/Kconfig.native-eth').read_bytes()
    base_hash = eth_lock['prepared-context'][KCONFIG]
    if text.endswith(new_k) and sha(text[:-len(new_k)]) == base_hash:
        receipt['kconfig'] = 'already-current'
    elif text.endswith(old_k) and sha(text[:-len(old_k)]) == base_hash:
        outputs[path] = text[:-len(old_k)] + new_k
        receipt['kconfig'] = {'file': KCONFIG, 'before': sha(text), 'after': sha(outputs[path])}
    else:
        raise SystemExit('STOP: native Kconfig block or its base differs')

    # mtk_eth_soc.c: the transform delta between 5c5461d6 and now.
    variant = [v for v in eth_lock['native']['mt6990']['variants'] if v['id'] == 'composed-common']
    if len(variant) != 1:
        raise SystemExit('STOP: no single composed-common MT6990 Ethernet variant')
    want = variant[0]['files'][ETH]['after']
    old_lock = json.loads(git_blob(git, OLD, 'host/native-eth-source.lock.json'))
    old_after = [v for v in old_lock['native']['mt6990']['variants'] if v['id'] == 'composed-common'][0]['files'][ETH]['after']
    path = safe(tree, ETH)
    raw = path.read_bytes()
    if sha(raw) == want:
        receipt['ethernet'] = 'already-current'
    elif sha(raw) == old_after:
        api = runpy.run_path(str(ppe / 'host/prepare-native-eth.py'))
        fe, one, g = api['function_edit'], api['replace_one'], api['guarded']
        t = raw.decode()
        for fn in ('static void mtk_clk_disable(', 'int mtk_hw_init('):
            t = fe(t, fn, lambda body: one(body, g('sc_native_eth_revoke(eth);'), g('sc_native_eth_pause(eth);')))
        t = fe(t, 'int mtk_open(', lambda body: one(body, '\n\tphylink_start(mac->phylink);',
                                                   '\n' + g('sc_native_eth_resume(eth);') + '\n\tphylink_start(mac->phylink);'))
        new = t.encode()
        if sha(new) != want:
            raise SystemExit('STOP: updated mtk_eth_soc.c is not the current postimage')
        outputs[path] = new
        receipt['ethernet'] = {'file': ETH, 'before': sha(raw), 'after': sha(new)}
    else:
        raise SystemExit('STOP: sealed mtk_eth_soc.c is neither the old nor the current postimage')

    # The MED owner step must produce (or have produced) the current postimage.
    med_want = [v for v in lock('mdma/med-owner-source.lock.json')['native']['mt6990']['variants']][0]['files'][MED]['after']
    med_now = med_after if med_after is not None else safe(tree, MED).read_bytes()
    if sha(med_now) != med_want:
        raise SystemExit('STOP: medmcu_helper.c is not the current MED postimage (run the owner update first)')
    receipt['med'] = 'current'
    return outputs, receipt
