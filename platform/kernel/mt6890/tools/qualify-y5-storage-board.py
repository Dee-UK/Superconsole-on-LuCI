#!/usr/bin/env python3
"""Select the independently compiled native Y5 MSDC lifetime consumer only."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess

BASE=Path(__file__).resolve().parents[1]
COMMON=BASE.parent/'common'
sha=lambda raw:hashlib.sha256(raw).hexdigest()


def frame_successor(final,artifacts,work):
    # The common framer refuses existing outputs. Publish a fresh stage only
    # after its readback passes, preserving both earlier DT payloads explicitly.
    subprocess.run(['python3','-I',str(COMMON/'tools/dt-table.py'),'--dtb',str(final),
        '--output',str(work/'kernel-storage-board.dtimg'),
        '--receipt',str(work/'storage-dt-framing.json')],check=True)
    for name in ['kernel-native-board.dtb','kernel-native-board.dtimg']:
        previous=artifacts/name.replace('kernel-native-board','kernel-pre-retention-board')
        if previous.exists():raise ValueError('preserve previous board stage')
    for name in ['kernel-native-board.dtb','kernel-native-board.dtimg']:
        shutil.copyfile(artifacts/name,artifacts/name.replace('kernel-native-board','kernel-pre-retention-board'))
    shutil.copyfile(final,artifacts/'kernel-native-board.dtb')
    shutil.copyfile(work/'kernel-storage-board.dtimg',artifacts/'kernel-native-board.dtimg')
    shutil.copyfile(work/'storage-dt-framing.json',artifacts/'storage-dt-framing.json')


def qualify(tree,artifacts,work,lk,profile_overlay=None,board_post_contract=None,phy_binding=None):
    if work.exists():raise ValueError('preserve existing native storage board stage')
    work.mkdir();dtc=tree.parents[1]/'output/scripts/dtc/dtc'
    board=artifacts/'kernel-native-board.dtb';before=board.read_bytes()
    if (artifacts/'storage-final-board.json').exists():raise ValueError('existing storage qualification')
    def run(path,*args):subprocess.run(['python3','-I',str(path),*map(str,args)],check=True)
    run(COMMON/'tools/prepare-board-dt.py','--board',board,
        '--contract',BASE/'dts/y5-domain-retention-board.contract.json','--dtc',dtc,'--output',work/'retention')
    final=work/'retention/kernel-native-board.dtb'
    if board_post_contract is not None:
        run(COMMON/'tools/prepare-board-dt.py','--board',final,
            '--contract',board_post_contract,'--dtc',dtc,'--output',work/'post-board')
        shutil.copyfile(final,artifacts/'kernel-pre-phy-board.dtb')
        final=work/'post-board/kernel-native-board.dtb'
        shutil.copyfile(work/'post-board/native-board-dt.json',artifacts/'phy-board-dt.json')
    if phy_binding is not None:
        run(COMMON/'tools/check-mdio-binding.py','--dtb',final,'--contract',phy_binding,
            '--config',artifacts/'kernel.config','--system-map',artifacts/'System.map',
            '--out',artifacts/'native-mdio-binding.json')
    shutil.copyfile(work/'retention/native-board-dt.json',artifacts/'storage-retention-board-dt.json')
    run(COMMON/'power/consumer/check-selection.py','--dtb',final,
        '--header',tree/'include/dt-bindings/power/mt6890-power.h',
        '--contract',BASE/'dts/y5-domain-retention.contract.json',
        '--domain-contract',BASE/'dts/y5-storage-power-domains.contract.json',
        '--vmlinux',tree.parents[1]/'output/vmlinux','--out',artifacts/'storage-native-domain-selection.json')
    run(COMMON/'tools/check-lk-root-handoff.py','--dtb',final,'--config',artifacts/'kernel.config',
        '--inventory',BASE/'dts/y5-storage-reference.json','--contract',BASE/'dts/y5-lk-root.contract.json',
        '--lk-board-header',lk/'target/evb6890v1_64_cpe_emmc/include/boot_part.h',
        '--out',artifacts/'storage-lk-root-handoff.json')
    run(COMMON/'tools/check-native-of-match.py','--dtb',final,'--vmlinux',tree.parents[1]/'output/vmlinux',
        '--table','msdc_of_ids','--node','/mmc@11230000','--node','/mmc@11240000',
        '--out',artifacts/'storage-native-mmc-match.json')
    # Retain edition-1 metadata for its original pipeline provenance. Only the
    # identified edition-2 report describes this independently selected candidate.
    shutil.copyfile(artifacts/'features.json',artifacts/'features-baseline-edition1.json')
    (artifacts/'features.json').unlink()
    cat=COMMON/'features/catalogue-v2.json';profile=COMMON/'features/profiles/y5-storage-candidate.json'
    profile_args=[]
    if profile_overlay is not None:
        profile_args=['--profile-overlay',profile_overlay]
        shutil.copyfile(profile_overlay,artifacts/'feature-profile-overlay.json')
    run(COMMON/'tools/feature-manifest.py','--catalogue',cat,'--profile',profile,*profile_args,
        '--config',artifacts/'kernel.config','--cohort',artifacts/'module-cohort.json','--output',artifacts/'features.json')
    feature=json.loads((artifacts/'features.json').read_text())['features']['power-domain-retention']
    if (feature['selection']!='selected' or feature['state']!='built-in'
            or feature['configuration-requirements-met'] is not True):
        raise ValueError('complete native domain retention feature not selected')
    shutil.copyfile(cat,artifacts/'feature-catalogue.json');shutil.copyfile(profile,artifacts/'feature-profile.json')
    if profile_overlay is not None:
        ppe=json.loads((artifacts/'features.json').read_text())['features']['native-ppe']
        if (ppe['selection']!='selected' or ppe['state']!='built-in'
                or ppe['configuration-requirements-met'] is not True):
            raise ValueError('complete native PPE feature not selected')
    frame_successor(final,artifacts,work)
    receipt={'version':1,'preceding-board-artifact':'kernel-pre-retention-board.dtb',
        'preceding-board-sha256':sha(before),'preceding-container-artifact':'kernel-pre-retention-board.dtimg',
        'final-board-artifact':'kernel-native-board.dtb',
        'final-board-sha256':sha(board.read_bytes()),'native-retention-selection':'storage-native-domain-selection.json',
        'native-mmc-match':'storage-native-mmc-match.json','lk-root-input':'storage-lk-root-handoff.json',
        'feature-catalogue-sha256':sha(cat.read_bytes()),'feature-profile-sha256':sha(profile.read_bytes()),
        'runtime-binding-proven':False,'system-suspend-qualified':False,'complete-DT-schema-qualified':False,
        'firmware-admitted':False,'hardware-qualified':False}
    (artifacts/'storage-final-board.json').write_text(json.dumps(receipt,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ['tree','artifacts','work','lk-source']:p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--profile-overlay',type=Path)
    p.add_argument('--board-post-contract',type=Path)
    p.add_argument('--phy-binding',type=Path)
    a=p.parse_args();qualify(a.tree,a.artifacts,a.work,a.lk_source,a.profile_overlay,a.board_post_contract,a.phy_binding)
