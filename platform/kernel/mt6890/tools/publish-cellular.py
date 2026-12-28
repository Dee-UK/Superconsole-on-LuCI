#!/usr/bin/env python3
"""Publish a reproduced, separately identified cellular software-fallback correction."""
import argparse
import base64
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
COHORT='e5-6.12.112-sc-cellular.1';BINARY='e5-6.12.112-sc-cellular-native.1'
CATALOGUE=COMMON/'features/catalogue-v3.json'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
load=lambda p:json.loads(p.read_text())
encoded=lambda value:(json.dumps(value,indent=2)+'\n').encode()


def profile_for(job):
    profile=load(COMMON/'features/profiles/e5-cellular-candidate.json')
    profile['board-contracts']['alpha-freeze'].update({'cohort-id':COHORT,
        'baseline-source':job['spec']['source']['commit'],'binary-source-cohort':BINARY,
        'scope':'Independent common cellular RX software-fallback correction; frozen Alpha.2/PPE/DSA unchanged'})
    return profile


def expected_sources(artifacts):
    lock=load(COMMON/'net/cellular/software-fallback-source.lock.json')
    expected={'drivers/misc/mediatek/eccci/hif/ccci_hif_dpmaif.c':lock['source-after-sha256']}
    for name,row in load(artifacts/'sspm-source.json')['files'].items():expected['drivers/misc/mediatek/sspm/v2/'+name]=row['after']
    bus=load(BASE/'cellular-source-review.lock.json')['native-pcie-provider'];expected[bus['path']]=bus['sha256']
    return expected


def check_rx(source,tests):
    lock=load(COMMON/'net/cellular/software-fallback-source.lock.json')
    if (source['source-before-sha256']!=lock['source-before-sha256'] or source['source-after-sha256']!=lock['source-after-sha256']
            or source['function-before-sha256']!=lock['function-before-sha256']
            or source['function-after-sha256']!=lock['function-after-sha256'] or source['legacy-HNAT-owner-added'] is not False
            or source['absent-legacy-hook']!='software-queue-delivery' or source['present-hook-zero']!='existing-owner-consumes'
            or source['present-hook-nonzero']!='software-queue-delivery' or source['DMA-or-descriptor-layout-changed'] is not False
            or source['native-no-HNAT-branch']!='unchanged'):raise ValueError('native RX source/ownership contract differs')
    host=load(REPO/'qualification/kernel/evidence/common-cellular-software-rx-20261129.json')
    if host['sanitizers'] is not True:raise ValueError('independent host sanitizer evidence required')
    host['sanitizers']=False
    if tests!=host or tests['actual-routine-cases']!=22176 or tests['unsafe-mutations-rejected']!=6:
        raise ValueError('native RX actual-routine regression differs')


def publish(a):
    for path in [a.stage,a.manifest,a.binary_manifest,a.profile,a.evidence]:
        if path.exists():raise ValueError('preserve existing corrective publication output')
    verify_job=runpy.run_path(str(BASE/'tools/publish-sspm-alpha.py'))['verify_job']
    j=verify_job(a.job,a.artifacts);r=verify_job(a.repeat_job,a.repeat_artifacts)
    comparable=runpy.run_path(str(BASE.parent/'mt6990/tools/publish-integrated.py'))['comparable']
    if (j['id']==r['id'] or j['target']!=r['target'] or j['kind']!=r['kind']
            or j['target']!='e5-250ma' or j['kind']!='cellular-fallback'
            or comparable(j['spec'])!=comparable(r['spec']) or j['artifact_sums']!=r['artifact_sums']):
        raise ValueError('two exact-code/input byte-identical cellular native builds required')
    for job,art in [(j,a.artifacts),(r,a.repeat_artifacts)]:
        if {p.name for p in art.iterdir()}!=set(job['artifact_sums'])|{'SHA256SUMS'}:raise ValueError('undeclared native artifacts')
        sums=''.join(h+'  '+n+'\n' for n,h in sorted(job['artifact_sums'].items()))
        if (art/'SHA256SUMS').read_text()!=sums:raise ValueError('native archive checksum sidecar differs')
    old=load(BASE/'cohorts/e5-alpha-2.json')
    if [x for x in j['spec']['inputs'] if x['dest']!='cellular']!=old['build']['inputs']:
        raise ValueError('undeclared frozen source/compiler input change')
    protected={'kernel.config','Module.symvers','module-cohort.json','modules.tar.gz','modules.order',
        'modules.builtin','modules.builtin.modinfo','features.json','kernel-runtime-calibration.dtb',
        'kernel-runtime-calibration.dtimg','wireless-calibration-dt.json','wireless-calibration-source.json',
        'bootstrap.json','fan-source-binding.json','regdb-certificates.json','regdb-wens.der','regdb-sforshee.der',
        'sspm-source.json','sspm-regression-tests.txt'}
    if any(j['artifact_sums'][name]!=old['artifacts'][name] for name in protected):raise ValueError('protected Alpha config/module/DT/bootstrap/SSPM changed')
    if j['artifact_sums']['Image.gz']==old['artifacts']['Image.gz']:raise ValueError('corrective kernel payload unchanged')
    for art in [a.artifacts,a.repeat_artifacts]:check_rx(load(art/'cellular-rx-source.json'),load(art/'cellular-rx-regression.json'))
    warnings_api=runpy.run_path(str(COMMON/'tools/check-warnings.py'))['compare']
    warnings=[]
    for job in [j,r]:
        result=warnings_api(Path(job['log']).read_text(),load(REPO/'qualification/kernel/compiler-warnings-v1.json'),'e5-250ma-swconfig')
        if not result['passed']:raise ValueError('new/increased corrective compiler warnings')
        warnings.append(result)
    derived,again=load(a.derived),load(a.repeat_derived)
    if derived!=again or derived['actual-source-hashes']!=expected_sources(a.artifacts):raise ValueError('independent ELF/source/bootstrap derivation differs')
    profile=profile_for(j)
    if derived['feature-firmware-inventory.json']['profile-sha256']!=sha(encoded(profile)):raise ValueError('source firmware review profile differs')
    art=a.repeat_artifacts if a.use_repeat else a.artifacts
    report=load(art/'module-cohort.json')
    if (report['module_count'],report['versioned_imports_matching'])!=(52,3102):raise ValueError('matching module cohort differs')
    with tempfile.TemporaryDirectory() as tmp:
        target=Path(tmp)
        with tarfile.open(art/'modules.tar.gz') as archive:archive.extractall(target,filter='data')
        if runpy.run_path(str(COMMON/'tools/verify-cohort.py'))['verify'](art/'Module.symvers',target,'6.12.112')!=report:
            raise ValueError('independent module/CRC closure differs')
    f=runpy.run_path(str(COMMON/'tools/feature-manifest.py'))
    features=f['resolve'](load(CATALOGUE),profile,f['settings'](art/'kernel.config'),report)
    features.update({'catalogue-sha256':sha(CATALOGUE.read_bytes()),'profile-sha256':sha(encoded(profile)),
        'config-sha256':j['artifact_sums']['kernel.config'],'module-cohort-sha256':j['artifact_sums']['module-cohort.json']})
    if 'pcie_mediatek_colgin' not in {x['name'] for x in features['features']['wireless-mt7915']['required-modules']}:
        raise ValueError('native PCIe host not declared by selected radio')
    for key in ['hardware-identity','wireless-calibration','wireless-firmware']:
        if features['board-contracts'][key]!=old['features']['board-contracts'][key]:raise ValueError('accepted identity/calibration/firmware contract changed')
    identity=derived['kernel-identity.json']
    if identity['bootstrap-sha256']!=old['artifacts']['bootstrap.cpio'] or identity['embedded-bootstrap-sha256']!=old['artifacts']['bootstrap.embedded.zst']:
        raise ValueError('embedded bootstrap changed')
    additions={'cellular-profile.json':encoded(profile),'cellular-features.json':encoded(features),
        'kernel-identity.json':encoded(identity),'feature-firmware-inventory.json':encoded(derived['feature-firmware-inventory.json']),
        'firmware-inventory.lock.json':(BASE/'alpha-firmware-inventory.lock.json').read_bytes(),
        'cellular-source-review.lock.json':(BASE/'cellular-source-review.lock.json').read_bytes()}
    if set(derived['base64-files'])!={'kernel.notes','bootstrap.cpio','bootstrap.embedded.zst'}:raise ValueError('unexpected ELF derivation files')
    additions.update({name:base64.b64decode(value,validate=True) for name,value in derived['base64-files'].items()})
    if set(additions)&set(j['artifact_sums']):raise ValueError('derived files would overwrite native payloads')
    a.stage.mkdir()
    for name in j['artifact_sums']:shutil.copyfile(art/name,a.stage/name)
    for name,raw in additions.items():(a.stage/name).write_bytes(raw)
    memory=runpy.run_path(str(COMMON/'reserved-memory/qualify.py'))['qualify'](a.stage)
    (a.stage/'boot-memory.json').write_bytes(encoded(memory))
    packer=REPO/'distribution/openwrt/targets/common/android_bootimg_v2.py';frame=runpy.run_path(str(packer))
    image=frame['pack']((art/'Image.gz').read_bytes(),(art/'kernel-runtime-calibration.dtimg').read_bytes(),'mt6890','bootopt=64S3,32N2,64N2',0x40000000,0x80000,0x1000000,0xf00000,0x2f00000,0x1f00000,0x20000,2048)
    ok,parsed,repacked=frame['reproduce'](image)
    if not ok or repacked!=image or len(image)>=33554432:raise ValueError('corrective boot framing differs')
    commit=subprocess.check_output(['git','-C',str(REPO),'rev-parse','HEAD'],text=True).strip()
    framing={'version':1,'observed':'New corrective kernel and unchanged DT packed/parsed offline; no signing or hardware operation',
        'packer-source-sha256':sha(packer.read_bytes()),'packer-source-commit':commit,'kernel-image-sha256':j['artifact_sums']['Image.gz'],
        'dt-image-sha256':j['artifact_sums']['kernel-runtime-calibration.dtimg'],'unsigned-container-sha256':sha(image),'unsigned-bytes':len(image),
        'boot-partition-bytes':33554432,'page-bytes':2048,'roundtrip-byte-identical':True,
        'kernel-and-dt-byte-identical':parsed['kernel']==(art/'Image.gz').read_bytes() and parsed['dtb']==(art/'kernel-runtime-calibration.dtimg').read_bytes(),
        'external-ramdisk-bytes':len(parsed['ramdisk']),'hardware-qualified':False,'deployment-authorised':False}
    (a.stage/'boot-framing.json').write_bytes(encoded(framing));spec=j['spec'];archive=j['archived']
    build={'id':j['id'],'source-commit':spec['source']['commit'],'source-tree':spec['source']['tree'],'clean-source-worktree':True,
        'profile-sha256':spec['profile_sha256'],'inputs':spec['inputs'],'recipe-sha256':spec['recipe_sha256'],'worker':spec['env'],
        'worker-definition-sha256':spec['env_sha256'],'archive-host':archive['nas_host'],'archive-path':archive['nas_path'],
        'archive-manifest-sha256':archive['manifest_sha256'],'capability-description-commit':commit,
        'capability-description-scope':'Declared common RX software-fallback correction; Alpha.2 config/modules/DT/bootstrap/SSPM retained; edition3 radio bus closure',
        'reproduction':{'job':r['id'],'archive-manifest-sha256':r['archived']['manifest_sha256'],'source-worktrees':[spec['source'],r['spec']['source']],
            'all-native-artifacts-byte-identical':len(j['artifact_sums']),'derived-ELF-source-evidence-identical':True}}
    observed=['Two clean exact-code/input full builds reproduce every native artifact and derived ELF/bootstrap/source evidence',
        'Native and host sanitizer actual-routine checks pass22176 cases and reject the original defect plus five unsafe mutations',
        '52 unchanged matching modules and3102 CRC imports independently recomputed; no new/increased compiler warning signature',
        'Alpha.2 DT/bootstrap/calibration/identity/SSPM contracts retained; new PCIe radio packaging requirement declared']
    limits=['Hardware cellular delivery, stability and NAT remain unqualified until a separately approved trial',
        'SC-OWRT must assemble a distinct image and pass native runtime-image admission against this exact cohort',
        'No HNAT provider/PPE prerequisite or native PPE change; frozen Alpha.2/PPE/DSA cohorts unchanged',
        'Fan DT/policy remains the frozen full-output reference; native cooling levels/thermal mapping are separate work']
    binary=copy.deepcopy(load(BASE/'cohorts/e5-runtime-1.json'))
    binary.update({'cohort-id':BINARY,'build':build,'artifacts':j['artifact_sums'].copy(),'features':load(art/'features.json'),
        'qualification':{'observed':observed,'limits':limits,'compiler-warnings':warnings[0],'hardware-qualified':False,'deployment-authorised':False}})
    m=copy.deepcopy(old);m.update({'cohort-id':COHORT,'build':build,'features':features})
    m['capabilities']['compiled'].append('Common missing-owner MED RX software fallback; existing callback ownership and error paths preserved')
    m['runtime-dependencies']['cellular-software-rx']={'source-proof':'cellular-rx-source.json','regression-proof':'cellular-rx-regression.json',
        'legacy-hw-nat-module-required':False,'native-PPE-required':False,'hardware-qualified':False}
    for volume in m['storage']['volumes']:
        if volume['name']=='rootfs_data':volume['autoresize']=False
    m['qualification'].update({'observed':observed,'limits':limits+old['qualification']['limits'][1:],'compiler-warnings':warnings[0]})
    m['assembly'].update({'freeze-id':'e5-cellular-1','binary-source-cohort':BINARY,'binary-artifacts':binary['artifacts'],
        'features-artifact':'cellular-features.json','profile-artifact':'cellular-profile.json'})
    m['artifacts']={p.name:sha(p.read_bytes()) for p in sorted(a.stage.iterdir())}
    sums=''.join(h+'  '+n+'\n' for n,h in sorted(m['artifacts'].items())).encode();m['artifacts']['SHA256SUMS']=sha(sums)
    verify=runpy.run_path(str(COMMON/'tools/verify-artifacts.py'))['verify']
    with tempfile.TemporaryDirectory() as tmp:
        validated=Path(tmp).resolve()
        for path in a.stage.iterdir():shutil.copyfile(path,validated/path.name)
        (validated/'SHA256SUMS').write_bytes(sums)
        verify(binary,validated);verify(m,validated,True,'platform-alpha')
    for path,value in [(a.manifest,m),(a.binary_manifest,binary),(a.profile,profile)]:path.write_bytes(encoded(value))
    evidence={'version':1,'cohort-id':COHORT,'source-cohort':BINARY,'original-job':j['id'],'reproduction-job':r['id'],
        'native-artifacts-byte-identical':len(j['artifact_sums']),'protected-alpha2-artifacts-unchanged':sorted(protected),
        'actual-routine-cases':22176,'unsafe-mutations-rejected':6,'module-count':52,'CRC-imports':3102,
        'software-assembly-admitted':True,'hardware-qualified':False,'deployment-authorised':False}
    a.evidence.write_bytes(encoded(evidence))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['job','repeat-job','artifacts','repeat-artifacts','derived','repeat-derived','stage','manifest','binary-manifest','profile','evidence']:
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--use-repeat',action='store_true');publish(p.parse_args())
