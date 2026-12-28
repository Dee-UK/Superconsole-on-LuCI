#!/usr/bin/env python3
"""Publish a reproduced combined module cohort; never admit ER701 firmware."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tarfile
import tempfile

BASE=Path(__file__).resolve().parents[1];COMMON=BASE.parent/'common';REPO=BASE.parents[2]
CAPTURE=runpy.run_path(str(COMMON/'tools/capture-native-kernel.py'))
COHORT='er701-6.18.44-sc-integrated.1';RELEASE='6.18.44-sc-mt6990.5'
SEAL='2ed84f32c10479a8ccec5a9c0bed904d7736f1233142642468d687f86df1365c'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
load=lambda p:json.loads(p.read_text())


def comparable(spec):
    result=copy.deepcopy(spec)
    if result.pop('no_archive',False) is not False:raise ValueError('verified archiving required')
    source=result['source']
    if set(source)!={'branch','commit','dirty','repository','tree'} or source['dirty'] is not False:
        raise ValueError('explicit clean source provenance required')
    if any(not re.fullmatch('[a-f0-9]{40}',source[k]) for k in ['commit','tree']):raise ValueError('full source object identities required')
    repository=source['repository']
    if set(repository)!={'common_dir','origin','path'} or not all(isinstance(v,str) and v for v in repository.values()):
        raise ValueError('explicit repository identity required')
    # Worktree paths/branch labels are provenance, not different source inputs.
    # Keep repository common-dir/origin, exact commit/tree and every build input.
    del source['branch'];del repository['path']
    return result


def native(job,artifacts):
    if (job['status']!='succeeded' or job['target']!='er701' or job['kind']!='integrated-kernel'
            or not job.get('archived',{}).get('verified_by')):raise ValueError('successful archived integrated compiler required')
    comparable(job['spec'])
    expected=set(job['artifact_sums'])
    if {p.name for p in artifacts.iterdir()}!=expected|{'SHA256SUMS'}:raise ValueError('undeclared native archive contents')
    for name,digest in job['artifact_sums'].items():
        if (not re.fullmatch('[A-Za-z0-9][A-Za-z0-9._+-]*',name) or (artifacts/name).is_symlink()
                or sha((artifacts/name).read_bytes())!=digest):raise ValueError('native artifact differs: '+name)
    sums=''.join(digest+'  '+name+'\n' for name,digest in sorted(job['artifact_sums'].items()))
    if (artifacts/'SHA256SUMS').read_text()!=sums:raise ValueError('native controller checksum sidecar differs')
    log=(artifacts/'native-compile.log').read_text()
    if any(token in log for token in [': warning:',': error:',': fatal error:']):
        raise ValueError('integrated native compiler diagnostics must be empty')
    return {n:h for n,h in job['artifact_sums'].items() if n!='native-compile.log'}


def stage_inputs(payloads,original,same,target):
    target.mkdir()
    for name in same:shutil.copyfile(payloads/name,target/name)
    # The packager verifies declared excluded inputs too. Always retain the
    # primary unmodified log for its fixed provenance hash, including when
    # independently regenerating payloads from the repeat archive.
    shutil.copyfile(original/'native-compile.log',target/'native-compile.log')


def publish(a):
    if a.manifest.exists() or a.stage.exists():raise ValueError('preserve existing publication outputs')
    first,repeat=load(a.job),load(a.repeat_job)
    same=native(first,a.artifacts);other=native(repeat,a.repeat_artifacts)
    if first['id']==repeat['id'] or comparable(first['spec'])!=comparable(repeat['spec']) or same!=other:
        raise ValueError('two independent exact-code/input deterministic compilations required')
    if len(same)!=29:raise ValueError('integrated deterministic compiler inventory differs')
    # Both source worktrees must belong to this authoritative repository.
    identity={'common_dir':subprocess.check_output(['git','-C',str(REPO),'rev-parse','--path-format=absolute','--git-common-dir'],text=True).strip(),
              'origin':subprocess.check_output(['git','-C',str(REPO),'remote','get-url','origin'],text=True).strip()}
    for job in [first,repeat]:
        source=job['spec']['source']
        if any(source['repository'][k]!=v for k,v in identity.items()):raise ValueError('foreign source repository')
        tree=subprocess.check_output(['git','-C',str(REPO),'rev-parse',source['commit']+'^{tree}'],text=True).strip()
        if tree!=source['tree']:raise ValueError('source commit/tree mismatch')
    state,again=load(a.state),load(a.repeat_state)
    for record,job in [(state,first),(again,repeat)]:
        if record['job']!=job['id'] or record['source-inventory-sha256']!=SEAL or record['source-entries']!=92313 or record['ELF64-AArch64'] is not True:
            raise ValueError('whole compiled-source/ELF state differs')
    for key in ['source-inventory-sha256','source-entries','vmlinux-sha256','vmlinux-bytes','ELF64-AArch64']:
        if state[key]!=again[key]:raise ValueError('complete source/ELF reproduction differs')
    debug=load(a.debug_reference)
    if (debug['private'] is not True or debug['independent-NAS-readback-identical'] is not True
            or sha(a.debug_archive.read_bytes())!=debug['sha256'] or a.debug_archive.stat().st_size!=debug['bytes']):
        raise ValueError('independent private debug preservation required')
    if CAPTURE['verify'](a.debug_archive,first['id'],SEAL,92313)!=state:raise ValueError('debug source/ELF capsule differs')
    art=a.repeat_artifacts if a.use_repeat else a.artifacts
    report=load(art/'module-cohort.json');features=load(art/'features.json');link=load(art/'native-ppe-link-proof.json')
    proof=runpy.run_path(str(BASE/'tools/check-integrated-compiler.py'))['check'](report,features)
    if proof!=load(art/'integrated-compiler-proof.json') or (report['module_count'],report['versioned_imports_matching'])!=(103,4107):
        raise ValueError('integrated module/feature proof differs')
    if (link['native-provider-full-kernel-link'] is not True or link['legacy-hnat-xt-wed-excluded'] is not True
            or link['compiler-warning-count']!=0 or link['source-inventory-sha256']!=SEAL):raise ValueError('native owner/link proof differs')
    if features['module-cohort-sha256']!=same['module-cohort.json'] or features['config-sha256']!=same['kernel.config']:
        raise ValueError('feature/kernel artifact identity differs')
    with tempfile.TemporaryDirectory() as tmp:
        target=Path(tmp)
        with tarfile.open(art/'modules.tar.gz') as archive:archive.extractall(target,filter='data')
        if runpy.run_path(str(COMMON/'tools/verify-cohort.py'))['verify'](art/'Module.symvers',target,RELEASE)!=report:
            raise ValueError('independent module CRC report differs')
    m=copy.deepcopy(load(BASE/'cohorts/er701-native-ppe-1.json'));spec=first['spec'];archive=first['archived']
    m['cohort-id']=COHORT;m['kernel-release']=RELEASE
    m['profile']['source-composition']='One sealed common MT6990 source with native RTL8189ES/PPE/MMC and shared mt76 EEPROM stages; no board/RF/firmware admission.'
    m['build']={'id':first['id'],'source-commit':spec['source']['commit'],'source-tree':spec['source']['tree'],
        'clean-source-worktree':True,'profile-sha256':spec['profile_sha256'],'archive-manifest-sha256':archive['manifest_sha256'],
        'archive-host':archive['nas_host'],'archive-path':archive['nas_path'],'inputs':spec['inputs'],'worker':spec['env'],
        'worker-definition-sha256':spec['env_sha256'],'recipe-sha256':spec['recipe_sha256'],
        'capability-description-commit':subprocess.check_output(['git','-C',str(REPO),'rev-parse','HEAD'],text=True).strip(),
        'source-composition':{'prepared-source-cas':'mt6990-integrated-source-v1','complete-native-inventory-sha256':SEAL,'source-entries':92313,
            'stages':'Exact sealed RTL/native-PPE/MMC/EEPROM union, independently reversed to the accepted native PPE reference',
            'residual-BSP-deltas-semantically-unreconciled':1092},
        'reproduction':{'job':repeat['id'],'archive-manifest-sha256':repeat['archived']['manifest_sha256'],
            'same-repository-commit-tree-profile-recipe-worker-inputs-settings':True,'source-worktrees':[first['spec']['source'],repeat['spec']['source']],
            'identical-artifacts':sorted(same),'complete-ELF-sha256':state['vmlinux-sha256'],'complete-ELF-bytes':state['vmlinux-bytes'],
            'postcompiler-whole-source-inventories-identical':True},
        'debug-preservation':debug,'packaging-excluded-artifacts':{'native-compile.log':first['artifact_sums']['native-compile.log']},
        'packaging-sidecars':{'SHA256SUMS':'Canonical deterministic native artifact hashes, excluding itself'},
        'packager':{'source':'platform/kernel/common/tools/package-cohort.py','sha256':sha((COMMON/'tools/package-cohort.py').read_bytes()),'format':'USTAR, epoch/uid/gid zero, fixed file modes'}}
    m['features']=features;m['artifacts']=dict(same)
    m['artifacts']['SHA256SUMS']=sha(''.join(h+'  '+n+'\n' for n,h in sorted(same.items())).encode())
    m['runtime-dependencies']['userspace-interfaces']=['Native cfg80211/nl80211 and standard OpenWrt wireless/supplicant/AP consumers',
        'Property-selected per-unit RAM calibration through the native firmware loader before SDIO probe',
        'Native nftables hardware flowtable TC_SETUP_FT, standard firewall4/netifd and native ethtool diagnostics',
        'Only the 103 modules CRC-verified for this exact '+RELEASE+' kernel']
    m['runtime-dependencies']['pending']+=['Actual RTL8189ES SDIO/parent supply-clock-reset/pwrseq DT and per-unit calibration/RF qualification',
        'Native MMC supply/pwrseq board declaration and physical storage/SDIO/recovery qualification']
    m['capabilities']={'compiled':['One matching RTL8189ES/cfg80211, native PPE/MED/MAC and native MMC source/kernel/module cohort',
        '103 modules/4107 CRC imports; all 29 deterministic native artifacts, complete source and unstripped ELF reproduced',
        'Native provider startup ordering and legacy HNAT/XT/WED exclusion'],
        'runtime-qualified':[],'wireless':'Software compiler/module closure only; board/per-unit/RF requirements retained',
        'native-ppe':'Initial IPv4 TCP routed Ethernet/cellular software qualification only; physical NAT/counters/fallback remain unqualified'}
    m['qualification']['observed']=['Two clean exact-code/input native compiler jobs succeeded with zero diagnostics',
        'Both archives independently NAS retrieved and every artifact checked; host CRC report identical',
        'All 29 deterministic compiler artifacts, 92313-entry whole source and complete ELF reproduced',
        'Sealed composition reversal, native link/owner/startup and matching radio component/module gates pass',
        'Unresolved board/firmware feature requirements preserved; compiler admission does not grant firmware admission']
    m['qualification']['limits']+=['RTL RF, per-unit calibration, real board DT and native MMC power/storage remain unqualified']
    stage_inputs(art,a.artifacts,same,a.stage)
    # The canonical packager owns SHA256SUMS and refuses it as an input.
    # Validate the complete resulting artifact set in a separate temporary tree.
    with tempfile.TemporaryDirectory() as tmp:
        validated=Path(tmp).resolve()
        for name in same:shutil.copyfile(a.stage/name,validated/name)
        (validated/'SHA256SUMS').write_text(''.join(h+'  '+n+'\n' for n,h in sorted(same.items())))
        runpy.run_path(str(COMMON/'tools/verify-artifacts.py'))['verify'](m,validated)
    a.manifest.write_text(json.dumps(m,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['job','repeat-job','artifacts','repeat-artifacts','state','repeat-state','debug-reference','debug-archive','stage','manifest']:
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--use-repeat',action='store_true');publish(p.parse_args())
