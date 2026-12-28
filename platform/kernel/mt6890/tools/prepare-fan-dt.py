#!/usr/bin/env python3
"""Preserve reference DT semantics while binding native PWM cooling and power."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile

DT_SHA='d825f5e7d551123f69943531dd8dc1915ad00c55f7c476e53dacaf5620e7185e'
IMAGE_SHA='a6e9071a5036dac0e059c9589967970afaad4dbd7cdee9e5e2e9692651ef3e1b'
BASE=Path(__file__).resolve().parents[1]

# Shared semantic parser serves all SoC/board DT qualification tools.
import runpy
properties = runpy.run_path(str(Path(__file__).resolve().parents[2]/'common/tools/fdt.py'))['properties']

def source_binding(path):
    raw=path.read_bytes()
    expected=(BASE.parents[2]/'qualification/kernel/evidence/e5-fan-source-binding-20261127.json').read_bytes()
    if raw!=expected:raise ValueError('fan source allocation proof differs')
    proof=json.loads(raw)
    if (proof['gpio-controller']!='/pinctrl@10005000' or
        proof['native-controller-line-derived']!=9 or proof['active-low'] is not False or
        proof['hardware-qualified'] is not False or proof['deployment-authorised'] is not False):
        raise ValueError('fan allocation proof does not describe this software binding')
    return {'proof-sha256':hashlib.sha256(raw).hexdigest(),'gpio-controller':proof['gpio-controller'],
            'line-derived':9,'active-low':False,'startup':'built-in pwm-fan MAX_PWM; full-output fallback',
            'physical-actuation-qualified':False,'deployment-authorised':False}

def validate(before,after):
    a,b=properties(before),properties(after)
    if set(b)!=set(a)|{'/fan','/regulator-fan'} or '/fan' in a or '/regulator-fan' in a:raise ValueError('unexpected DT nodes')
    gpio=a['/pinctrl@10005000']['phandle']
    if a['/ethernet@11021000'].get('status',b'okay\0') in (b'okay\0',b'ok\0'):
        raise ValueError('legacy RGMII pin owner must remain unavailable')
    for path,props in a.items():
        for key,value in props.items():
            if (key in ('gpio','gpios') or key.endswith('-gpios')) and len(value)%12==0:
                for offset in range(0,len(value),12):
                    if value[offset:offset+8]==gpio+struct.pack('>I',9):
                        raise ValueError('fan GPIO already has a DT consumer: '+path)
    for path,props in a.items():
        actual=dict(b[path])
        if path=='/pwm@10048000':actual.pop('phandle',None)
        if actual!=props:raise ValueError('unrelated DT change: '+path)
    fan=b['/fan'];provider=b['/pwm@10048000'];power=b['/regulator-fan']
    expected={'compatible':b'regulator-fixed\0','regulator-name':b'fan-power\0',
              'gpio':gpio+struct.pack('>II',9,0),'enable-active-high':b'',
              'regulator-boot-on':b'','status':b'okay\0','phandle':power.get('phandle')}
    phandle=power.get('phandle',b'')
    used=[v['phandle'] for k,v in b.items() if k!='/regulator-fan' and 'phandle' in v]
    if (len(phandle)!=4 or phandle in (struct.pack('>I',0),struct.pack('>I',0xffffffff)) or
        phandle in used or power!=expected):
        raise ValueError('incorrect fan GPIO supply or guessed voltage')
    if fan!={'compatible':b'pwm-fan\0','pwms':provider['phandle']+struct.pack('>II',3,1000000),'#cooling-cells':struct.pack('>I',2),'status':b'okay\0','fan-supply':power['phandle'],'cooling-levels':struct.pack('>I',255)}:
        raise ValueError('incorrect native fan binding or unsafe startup level')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('board','addon','output'):p.add_argument('--'+arg,type=Path,required=True)
    p.add_argument('--profile',type=Path,required=True)
    p.add_argument('--source-proof',type=Path,required=True)
    p.add_argument('--dtc',required=True);a=p.parse_args()
    if a.output.exists():raise ValueError('output exists')
    cooling_proof=source_binding(a.source_proof)
    base=(a.board/'e5-reference.dtb').read_bytes();image=(a.board/'e5-reference.dtimg').read_bytes()
    if hashlib.sha256(base).hexdigest()!=DT_SHA or hashlib.sha256(image).hexdigest()!=IMAGE_SHA:raise ValueError('reference DT identity differs')
    binding_receipt=None
    baseline=base
    if a.profile:
        baseline,binding_receipt=runpy.run_path(str(Path(__file__).resolve().parents[2]/'common/tools/prepare-firmware-bindings.py'))['from_profile'](base,a.profile,a.dtc)
    with tempfile.TemporaryDirectory() as t:
        src=Path(t)/'board.dts';out=Path(t)/'board.dtb';original=Path(t)/'original.dtb'
        original.write_bytes(baseline)
        subprocess.run([a.dtc,'-q','-I','dtb','-O','dts','-o',str(src),str(original)],check=True)
        with src.open('a') as f:f.write('\n'+a.addon.read_text())
        subprocess.run([a.dtc,'-q','-I','dts','-O','dtb','-o',str(out),str(src)],check=True)
        dt=out.read_bytes();validate(baseline,dt)
    size,offset=struct.unpack_from('>II',image,32)
    if image[offset:offset+size]!=base or offset+size!=len(image):raise ValueError('unexpected DT image layout')
    framed=bytearray(image[:offset]+dt);struct.pack_into('>I',framed,4,len(framed));struct.pack_into('>I',framed,32,len(dt))
    a.output.mkdir(mode=0o700)
    for name,data in [('e5-fan-candidate.dtb',dt),('e5-fan-candidate.dtimg',framed)]:
        dest=a.output/name;dest.write_bytes(data);dest.chmod(0o600)
    (a.output/'fan-dt.json').write_text(json.dumps({'input-dtb-sha256':DT_SHA,'input-dtimg-sha256':IMAGE_SHA,'addon-sha256':hashlib.sha256(a.addon.read_bytes()).hexdigest(),'dtc-sha256':hashlib.sha256(Path(a.dtc).read_bytes()).hexdigest(),'artifacts':{n:hashlib.sha256((a.output/n).read_bytes()).hexdigest() for n in ('e5-fan-candidate.dtb','e5-fan-candidate.dtimg')},'fan-status':'okay; software candidate only, never deployed','enable-gpio':'pinctrl@10005000 controller line9 active-high; source-derived from exact stock allocation, not native global numbering','source-binding-evidence':'qualification/kernel/evidence/e5-fan-source-binding-20261127.json','native-cooling':cooling_proof,'firmware-services':binding_receipt,'semantic-check':'declared firmware booleans, PWM phandle and native fan/power nodes only; other reference properties preserved','contains-private-calibration':True,'hardware-qualified':False},indent=2)+'\n')
