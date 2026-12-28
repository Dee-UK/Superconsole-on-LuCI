#!/usr/bin/env python3
"""Verify compiled optional hardening postimages and the exact accepted diagnostic ceiling."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import runpy

BASE=Path(__file__).resolve().parent
sha=lambda raw:hashlib.sha256(raw).hexdigest()


def warning_ceiling(raw,profile):
    pins=json.loads((BASE/'hardening-warning-reference.json').read_text())
    if sha(raw)!=pins['base-sha256']:raise ValueError('hardening warning baseline differs')
    ceilings=json.loads(raw);record=pins['profiles'][profile]
    counts=Counter(ceilings['profiles'][profile]['counts'])
    for key,value in record['removed-counts'].items():
        if type(value)is not int or value<=0 or value>counts[key]:raise ValueError('invalid accepted diagnostic subtraction')
        counts[key]-=value
        if not counts[key]:del counts[key]
    ceilings['profiles'][profile]['counts']=dict(counts)
    if sum(counts.values())!=record['observed-warning-count']:raise ValueError('accepted diagnostic count differs')
    return ceilings,record


def qualify(tree,artifacts,baseline,profile):
    ceilings,record=warning_ceiling(baseline.read_bytes(),profile)
    warnings=runpy.run_path(str(BASE.parent/'tools/check-warnings.py'))['compare'](
        (artifacts/'native-compile.log').read_text(),ceilings,profile)
    if not warnings['passed']:raise ValueError('new/increased diagnostics against accepted SSPM cohort')
    memory=runpy.run_path(str(BASE/'qualify.py'))['qualify']
    expected=memory(artifacts,'kernel-native-board.dtb',None) if profile=='y5-210mu' else memory(artifacts)
    if json.loads((artifacts/'boot-memory.json').read_text())!=expected:raise ValueError('compiled SSPM/DT geometry proof differs')
    sources={}
    sspm=json.loads((BASE/'source.lock.json').read_text())
    for name,row in sspm['files'].items():
        path='drivers/misc/mediatek/sspm/v2/'+name
        digest=sha((tree/path).read_bytes())
        if digest!=row['after']:raise ValueError('compiled SSPM source differs: '+name)
        sources[path]=digest
    for stage in ('mcupm','atf'):
        lock=json.loads((BASE/stage/'source.lock.json').read_text())
        proof=json.loads((artifacts/(stage+'-source.json')).read_text())
        name=lock['source'];digest=sha((tree/name).read_bytes())
        if digest!=lock['after'] or proof['before-sha256']!=lock['before'] or proof['after-sha256']!=digest:raise ValueError('compiled '+stage+' source differs')
        sources[name]=digest
        if stage=='atf':
            k=lock['kconfig'];actual=sha((tree/k['source']).read_bytes())
            if actual!=k['after'] or proof['kconfig']['after-sha256']!=actual:raise ValueError('compiled ATF Kconfig differs')
            sources[k['source']]=actual
        model=json.loads((artifacts/(stage+'-caller-model.json')).read_text())
        if not model['actual-driver-callers-tested'] or model['source-after-sha256']!=digest:raise ValueError('actual '+stage+' caller model differs')
    config=(artifacts/'kernel.config').read_text().splitlines()
    for key in ['CONFIG_MTK_TINYSYS_MCUPM_SUPPORT','CONFIG_MTK_ATF_LOGGER','CONFIG_OF_RESERVED_MEM']:
        if key+'=y' not in config:raise ValueError('hardening consumer disabled: '+key)
    return {'version':1,'scope':'Full compiled common MT6890 memory hardening candidate; firmware/board hardware admission separate',
        'source-postimages-unchanged-through-compilation':sources,'accepted-warning-reference':record,
        'compiler-diagnostics':warnings,'common-SSPM-proof':'boot-memory.json',
        'frozen-E5-cohorts-changed':False,'firmware-assembly-admitted':False,'hardware-qualified':False}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('tree','artifacts','baseline','output'):p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--profile',required=True);a=p.parse_args()
    if a.output.exists():raise ValueError('hardening qualification receipt exists')
    a.output.write_text(json.dumps(qualify(a.tree,a.artifacts,a.baseline,a.profile),indent=2)+'\n')
