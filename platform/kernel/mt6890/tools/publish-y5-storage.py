#!/usr/bin/env python3
"""Package two independently verified Y5 storage builds; never admit firmware."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys

BASE=Path(__file__).resolve().parents[1]
COMMON=BASE.parent/'common'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
read=lambda path:json.loads(path.read_text())


def compare(first,repeat,one,two,native1,native2):
    for job in [first,repeat]:
        if job.get('status')!='succeeded' or not job.get('archived',{}).get('verified_by'):
            raise ValueError('two independently archived successful jobs required')
        if job['spec']['source']['dirty']:raise ValueError('unclean compiler source')
    for key in ['profile_sha256','recipe_sha256','env','env_sha256','inputs','env_vars','hostname','binds','resources']:
        if first['spec'][key]!=repeat['spec'][key]:raise ValueError('repeat compiler input differs: '+key)
    for key in ['commit','tree']:
        if first['spec']['source'][key]!=repeat['spec']['source'][key]:raise ValueError('repeat compiler source differs')
    if first['id']==repeat['id']:raise ValueError('independent repeat required')
    if set(first['artifact_sums'])!=set(repeat['artifact_sums']):raise ValueError('repeat artifact inventory differs')
    for key in ['source-entries','source-inventory-sha256','vmlinux-sha256','vmlinux-bytes','ELF64-AArch64']:
        if native1[key]!=native2[key]:raise ValueError('complete native source/ELF differs: '+key)
    if native1['ELF64-AArch64'] is not True:raise ValueError('actual native ELF required')
    expected={
        'drivers/mmc/host/mtk-sd.c':'fd75a415d4e805631f1606f1fa00b3d349fa9a5894cbcdafb04c1ec0df95dd87',
        'drivers/pmdomain/mediatek/mtk-genpd-consumer.c':'4f9005a5e2b3d40ed7a61ec57ea9fda044e9cca3a838ac531c9ee66ee95dab48'}
    for job,root,native in [(first,one,native1),(repeat,two,native2)]:
        if (any(native.get('driver-postimages',{}).get(n)!=h for n,h in expected.items())
                or not re.fullmatch('[0-9a-f]{64}',native['source-inventory-sha256'])
                or not re.fullmatch('[0-9a-f]{64}',native['vmlinux-sha256'])
                or type(native['source-entries']) is not int or native['source-entries']<1
                or type(native['vmlinux-bytes']) is not int or native['vmlinux-bytes']<64):
            raise ValueError('native source/ELF evidence incomplete')
        if native['job']!=job['id']:raise ValueError('native source evidence from another job')
        names={p.name for p in root.iterdir()}
        # NAS archives contain the controller's checksum sidecar in addition to
        # the native payload map. Verify it exactly; never silently ignore extras.
        if names not in [set(job['artifact_sums']),set(job['artifact_sums'])|{'SHA256SUMS'}]:
            raise ValueError('retrieved inventory differs')
        if 'SHA256SUMS' in names:
            sums=''.join(h+'  '+n+'\n' for n,h in sorted(job['artifact_sums'].items())).encode()
            if (root/'SHA256SUMS').is_symlink() or (root/'SHA256SUMS').read_bytes()!=sums:
                raise ValueError('controller checksum sidecar differs')
        for name,h in job['artifact_sums'].items():
            if not (root/name).is_file() or (root/name).is_symlink() or sha((root/name).read_bytes())!=h:
                raise ValueError('retrieved artifact differs: '+name)
        match=read(root/'storage-native-domain-selection.json')['native-driver-binding']
        if match['kernel-elf-sha256']!=native['vmlinux-sha256']:raise ValueError('OF proof from another ELF')
        mod=read(root/'module-cohort.json')
        if mod['module_count']!=50 or mod['versioned_imports_matching']!=2267:
            raise ValueError('unexpected matching module cohort')
        final=read(root/'storage-final-board.json')
        if final['final-board-sha256']!=job['artifact_sums']['kernel-native-board.dtb']:
            raise ValueError('final board differs')
    deterministic=sorted(n for n in first['artifact_sums'] if n!='native-compile.log')
    if any(first['artifact_sums'][n]!=repeat['artifact_sums'][n] for n in deterministic):
        raise ValueError('deterministic native artifact differs')
    return deterministic


def publish(a):
    first,repeat=read(a.first_job),read(a.repeat_job)
    one,two=a.first_artifacts,a.repeat_artifacts
    native1,native2=read(a.first_native),read(a.repeat_native)
    same=compare(first,repeat,one,two,native1,native2)
    if not re.fullmatch('[0-9a-f]{40}',a.publisher_commit):raise ValueError('publisher commit required')
    root=BASE.parents[2]
    relative=Path(__file__).resolve().relative_to(root)
    if subprocess.check_output(['git','-C',str(root),'show',a.publisher_commit+':'+str(relative)])!=Path(__file__).read_bytes():
        raise ValueError('publisher source commit differs')
    if a.stage.exists() or a.manifest.exists() or a.tar.exists():raise ValueError('preserve existing publication outputs')
    debug=read(a.debug_reference)
    if (debug.get('job')!=first['id'] or debug.get('independently-NAS-verified') is not True
            or debug.get('full-ELF-sha256')!=native1['vmlinux-sha256']):
        raise ValueError('matching independently verified debug reference required')
    a.stage.mkdir()
    for name in first['artifact_sums']:shutil.copyfile((two if a.use_repeat else one)/name,a.stage/name)
    # The non-deterministic compiler log is retained as hash-checked provenance;
    # canonical release uses the first log exclusion for both regenerations.
    shutil.copyfile(one/'native-compile.log',a.stage/'native-compile.log')
    (a.stage/'postcompiler-source.json').write_text(json.dumps(native1,indent=2)+'\n')
    m=copy.deepcopy(read(BASE/'cohorts/y5-memory-1.json'))
    m['cohort-id']='y5-6.12.112-sc-storage.1'
    s=first['spec'];ar=first['archived']
    m['build']={'id':first['id'],'source-commit':s['source']['commit'],'source-tree':s['source']['tree'],
        'clean-source-worktree':True,'profile-sha256':s['profile_sha256'],
        'archive-manifest-sha256':ar['manifest_sha256'],'archive-host':ar['nas_host'],'archive-path':ar['nas_path'],
        'inputs':s['inputs'],'worker':s['env'],'worker-definition-sha256':s['env_sha256'],'recipe-sha256':s['recipe_sha256'],
        'packaging-source-commit':a.publisher_commit,'packager-source':str(relative),
        'packaging-excluded-artifacts':{'native-compile.log':first['artifact_sums']['native-compile.log']},
        'packaging-sidecars':{'postcompiler-source.json':'Observed exact prepared source, full ELF and selected native driver hashes; complete inventory and ELF preserved privately','SHA256SUMS':'Canonical payload hashes excluding itself'},
        'reproduction':{'job':repeat['id'],'archive-manifest-sha256':repeat['archived']['manifest_sha256'],
            'same-compiler-inputs':True,'identical-native-artifacts':same,'whole-source-inventories-identical':True,
            'full-ELF-sha256':native1['vmlinux-sha256'],'full-ELF-bytes':native1['vmlinux-bytes']},
        'debug-reference':debug}
    m['profile']['source-composition']='One common MT6890 source composition; selected native MT6880/MMC resource profile and common native genpd consumer. Board-specific DT selection only. Residual BSP reconciliation and exact historical build8 recovery remain distinct.'
    m['features']=read(a.stage/'features.json')
    m['device-tree'].update({'status':'Separately identified generic normalized Y5 DT: correct SGMII1 domain, explicit MSDC runtime lifetime consumer, four inherited SGMII helpers disabled and LK exact root seed. No per-unit identity.',
        'preparation-contract':'platform/kernel/mt6890/dts/y5-domain-retention-board.contract.json',
        'normalization-receipt':'storage-retention-board-dt.json','final-receipt':'storage-final-board.json',
        'reserved-memory-receipt':'mmc-boot-memory-framed.json'})
    m['boot']['pending']=['Installed LK binary/configuration, root-signature hash coverage/security/fallback and native OpenWrt boot/root/recovery assembly qualification','Stable physical identity, matching runtime firmware and independently approved hardware trial']
    m['boot']['native-DT-framing']={'receipt':'storage-dt-framing.json','source-and-memory-receipt':'mmc-boot-memory-framed.json','source-derived-root-handoff':'storage-lk-root-handoff.json','matching-live-LK-qualified':False,'new-boot-image-assembled':False}
    m['storage']={'complete':False,'selection':'Native Linux MT6880/MMC host, TOP resources, DT VCORE supply/request, eMMC/GPT and explicit native MSDC runtime lifetime consumer; NAND/UBI unselected',
        'software-receipts':['mmc-source.json','mmc-model.json','storage-native-mmc-match.json','storage-native-domain-selection.json','storage-lk-root-handoff.json'],
        'pending':['Physical eMMC data path, timing/voltage and boot-time native power-domain binding','Installed LK root/security/rollback and native OpenWrt recovery/update qualification','System sleep/context restore unqualified; do not enable suspend policy from this cohort']}
    m['runtime-dependencies']['power-domain-retention']={'implementation':'Common native genpd runtime-PM lifetime consumer; selected MSDC only, inherited SGMII helpers disabled','userspace-helper-required':False,'runtime-binding-proven':False,'system-suspend-qualified':False}
    m['runtime-dependencies']['pending'] += ['Installed LK/security and physical eMMC/runtime-PM qualification; source root substitution is not live bootloader proof']
    m['capabilities']['compiled'] += ['Native MT6880/MT6890 MMC match data and TOP/VCORE resource/error handling','Default-off common MT6890/MT6990 genpd lifetime driver selected for Y5 MSDC only','Source-derived LK seed, A/B labelled storage geometry and early dependency checks']
    m['qualification']={'observed':['Two clean exact-input native jobs and all deterministic artifacts, complete source inventory and ELF reproduce','Both archives independently NAS retrieved and every artifact hash verified','50 matching modules / 2267 CRC imports; no added/increased diagnostics','Actual linked MMC and fixed genpd OF tables match selected DT nodes; eight native power links and exact root seed/partition/early-config checks pass','Raw and framed SSPM memory admission passes; all preceding board payloads and receipts retained'],
        'limits':['Software/module-packaging scope only; firmware assembly and deployment refused','Matching installed LK/security/signature/recovery, unit identity, runtime firmware and physical storage/power remain unqualified','System suspend/context and complete DT-schema admission unqualified','Frozen E5 Alpha/PPE/DSA cohorts and earlier Y5 cohorts unchanged'],
        'hardware-qualified':False,'deployment-authorised':False}
    m['artifacts']={p.name:sha(p.read_bytes()) for p in sorted(a.stage.iterdir()) if p.name!='native-compile.log'}
    sums=''.join(h+'  '+n+'\n' for n,h in sorted(m['artifacts'].items())).encode()
    m['artifacts']['SHA256SUMS']=sha(sums)
    runpy.run_path(str(COMMON/'tools/verify-artifacts.py'))['validate'](m)
    a.manifest.write_text(json.dumps(m,indent=2)+'\n')
    subprocess.run([sys.executable,'-I',str(COMMON/'tools/package-cohort.py'),'--manifest',str(a.manifest),'--artifacts',str(a.stage),'--output',str(a.tar)],check=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ['first-job','repeat-job','first-artifacts','repeat-artifacts','first-native','repeat-native','debug-reference','stage','manifest','tar']:p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--publisher-commit',required=True);p.add_argument('--use-repeat',action='store_true')
    publish(p.parse_args())
