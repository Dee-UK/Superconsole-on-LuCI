#!/usr/bin/env python3
"""Describe a reproduced KR-08 corrective cohort without modifying native payloads.

Requires independently retrieved artifacts from two successful scbuild archives,
plus separately derived native ELF/bootstrap/firmware evidence. Never deploys.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import tarfile
BASE=Path(__file__).resolve().parents[1]
COMMON=BASE.parent/'common'
REPO=BASE.parents[2]
sha=lambda b:hashlib.sha256(b).hexdigest()
load=lambda p:json.loads(p.read_text())
write=lambda p,v:p.write_text(json.dumps(v,indent=2)+'\n')


def verify_job(path,artifacts):
    job=load(path)
    if job['status']!='succeeded' or job['spec']['source']['dirty'] is not False or not job.get('archived',{}).get('verified_by'):
        raise ValueError('clean successful NAS-verified native job required')
    for name,value in job['artifact_sums'].items():
        if sha((artifacts/name).read_bytes())!=value:raise ValueError('native archive hash differs: '+name)
    return job


def publish(jobpath,repropath,art,reproart,output,sourceoutput,profileoutput):
    for p in (output,sourceoutput,profileoutput):
        if p.exists():raise ValueError('publication output already exists')
    j=verify_job(jobpath,art);r=verify_job(repropath,reproart)
    if j['spec']!=r['spec'] or j['artifact_sums']!=r['artifact_sums'] or j['id']==r['id']:
        raise ValueError('two independent identical-input byte-identical jobs required')
    old=load(BASE/'cohorts/e5-alpha-1.json');binary=load(BASE/'cohorts/e5-runtime-1.json')
    unchanged={'kernel.config','Module.symvers','module-cohort.json','features.json','modules.tar.gz','modules.order','modules.builtin','modules.builtin.modinfo','kernel-runtime-calibration.dtb','kernel-runtime-calibration.dtimg','wireless-calibration-dt.json','wireless-calibration-source.json','bootstrap.json','fan-source-binding.json','regdb-certificates.json','regdb-wens.der','regdb-sforshee.der'}
    if any(j['artifact_sums'][n]!=old['artifacts'][n] for n in unchanged):
        raise ValueError('corrective build changed a frozen feature/config/module/DT/bootstrap input')
    if j['artifact_sums']['Image.gz']==old['artifacts']['Image.gz']:
        raise ValueError('corrective image did not change')
    report=load(art/'module-cohort.json')
    if (report['module_count'],report['versioned_imports_matching'])!=(52,3102):raise ValueError('module cohort closure differs')
    # Independently parse every module and CRC, rather than trusting its receipt.
    with tempfile.TemporaryDirectory() as d:
        target=Path(d)
        with tarfile.open(art/'modules.tar.gz') as tar:tar.extractall(target,filter='data')
        actual=runpy.run_path(str(COMMON/'tools/verify-cohort.py'))['verify'](art/'Module.symvers',target,'6.12.112')
        if actual!=report:raise ValueError('independent module CRC recomputation differs')
    archive=j['archived'];spec=j['spec']
    build={'id':j['id'],'source-commit':spec['source']['commit'],'source-tree':spec['source']['tree'],'clean-source-worktree':True,'profile-sha256':spec['profile_sha256'],'archive-manifest-sha256':archive['manifest_sha256'],'archive-host':archive['nas_host'],'archive-path':archive['nas_path'],'inputs':spec['inputs'],'worker':spec['env'],'worker-definition-sha256':spec['env_sha256'],'recipe-sha256':spec['recipe_sha256'],'capability-description-commit':subprocess.check_output(['git','-C',str(REPO),'rev-parse','HEAD'],text=True).strip(),'capability-description-scope':'Separate corrective Alpha descriptor; native compiler payloads unchanged after compilation. Exact Alpha.1 config/features/modules/DT/bootstrap retained; declared SSPM source correction.'}
    binary['cohort-id']='e5-6.12.112-sc-sspm.1';binary['build']=build;binary['artifacts']=j['artifact_sums'].copy()
    binary['qualification']={'observed':['Two clean identical-input native compilations independently NAS-verified and byte-identical for all native artifacts','52 exact modules and 3102 CRC imports independently recomputed','Checked reserved-memory source, actual compiled-layout regression and mandatory initialization error propagation'], 'limits':['Module-packaging binary origin for separately published corrective Alpha.2','No hardware qualification or deployment authorization'],'hardware-qualified':False,'deployment-authorised':False}
    profile=load(COMMON/'features/profiles/e5-platform-alpha-1.json')
    profile['board-contracts']['alpha-freeze'].update({'cohort-id':'e5-6.12.112-sc-alpha.2','baseline-source':spec['source']['commit'],'binary-source-cohort':binary['cohort-id'],'scope':'Frozen KR-08 corrective Platform Alpha input; original Alpha.1 unchanged; later enhancements use independent cohorts'})
    write(profileoutput,profile);(art/'alpha-profile.json').write_bytes(profileoutput.read_bytes())
    features=copy.deepcopy(old['features']);features['profile-sha256']=sha(profileoutput.read_bytes());features['board-contracts']['alpha-freeze']=copy.deepcopy(profile['board-contracts']['alpha-freeze'])
    write(art/'alpha-features.json',features)
    inventory=load(art/'feature-firmware-inventory.json')
    if inventory['profile-sha256']!=old['features']['profile-sha256']:
        raise ValueError('native firmware source review must first use the preserved Alpha feature profile')
    inventory['profile-sha256']=features['profile-sha256']
    write(art/'feature-firmware-inventory.json',inventory)
    memory=runpy.run_path(str(COMMON/'reserved-memory/qualify.py'))['qualify'](art);write(art/'boot-memory.json',memory)
    identity=load(art/'kernel-identity.json')
    if identity['bootstrap-sha256']!=old['artifacts']['bootstrap.cpio'] or identity['embedded-bootstrap-sha256']!=old['artifacts']['bootstrap.embedded.zst']:
        raise ValueError('bootstrap changed')
    packer=REPO/'distribution/openwrt/targets/common/android_bootimg_v2.py';b=runpy.run_path(str(packer));image=b['pack']((art/'Image.gz').read_bytes(),(art/'kernel-runtime-calibration.dtimg').read_bytes(),'mt6890','bootopt=64S3,32N2,64N2',0x40000000,0x80000,0x1000000,0xf00000,0x2f00000,0x1f00000,0x20000,2048)
    ok,parsed,repacked=b['reproduce'](image)
    if not ok or image!=repacked or len(image)>=33554432:raise ValueError('native framing differs')
    # Preserve the receipt schema while binding every identity to this new payload.
    framing={'version':1,'observed':'Exact corrective kernel and unchanged runtime DT table packed and parsed offline; no signing or hardware operation','packer-source-sha256':sha(packer.read_bytes()),'packer-source-commit':build['capability-description-commit'],'kernel-image-sha256':sha((art/'Image.gz').read_bytes()),'dt-image-sha256':sha((art/'kernel-runtime-calibration.dtimg').read_bytes()),'unsigned-container-sha256':sha(image),'unsigned-bytes':len(image),'boot-partition-bytes':33554432,'page-bytes':2048,'roundtrip-byte-identical':True,'kernel-and-dt-byte-identical':parsed['kernel']==(art/'Image.gz').read_bytes() and parsed['dtb']==(art/'kernel-runtime-calibration.dtimg').read_bytes(),'external-ramdisk-bytes':len(parsed['ramdisk']),'hardware-qualified':False,'deployment-authorised':False}
    write(art/'boot-framing.json',framing)
    m=copy.deepcopy(old);m['cohort-id']='e5-6.12.112-sc-alpha.2';m['build']=build;m['features']=features
    m['artifacts']={p.name:sha(p.read_bytes()) for p in sorted(art.iterdir()) if p.is_file() and p.name!='SHA256SUMS'}
    sums=''.join(value+'  '+name+'\n' for name,value in sorted(m['artifacts'].items())).encode()
    (art/'SHA256SUMS').write_bytes(sums)
    m['artifacts']['SHA256SUMS']=sha(sums)
    m['assembly'].update({'version':2,'freeze-id':'e5-platform-alpha-2','binary-source-cohort':binary['cohort-id'],'binary-artifacts':binary['artifacts'],'boot-memory-artifact':'boot-memory.json'})
    m['qualification']['observed']=binary['qualification']['observed']+['All Alpha.1 selected features, matching modules, DT/calibration bindings, bootstrap and firmware requirements retained','Native boot framing and assembly-v2 boot-memory evidence recomputed against this exact new Image']
    m['qualification']['limits']=['KR-08 software correction only; successful mandatory SSPM initialization and full boot require an owner-approved hardware trial','New root filesystem/signed boot and independent native runtime-image admission must be assembled by SC-OWRT against this exact corrective cohort']+old['qualification']['limits'][1:]
    checker=runpy.run_path(str(COMMON/'tools/verify-artifacts.py'))
    checker['verify'](binary,art);checker['verify'](m,art,True,'platform-alpha')
    write(sourceoutput,binary);write(output,m)
    return {'version':1,'cohort-id':m['cohort-id'],'original-job':j['id'],'reproduction-job':r['id'],'native-artifacts-byte-identical':len(j['artifact_sums']),'unchanged-frozen-artifacts':sorted(unchanged),'module-count':52,'crc-imports':3102,'software-assembly-admitted':True,'hardware-qualified':False,'deployment-authorised':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('job','reproduction-job','artifacts','reproduction-artifacts','manifest','binary-manifest','profile','evidence'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    if a.evidence.exists():raise ValueError('evidence output already exists')
    result=publish(a.job,a.reproduction_job,a.artifacts,a.reproduction_artifacts,a.manifest,a.binary_manifest,a.profile);write(a.evidence,result)
