#!/usr/bin/env python3
"""Build and semantically validate a private E5 native DSA DT candidate."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile

BASE = Path(__file__).resolve().parents[1]
properties = runpy.run_path(str(BASE.parent/'common/tools/fdt.py'))['properties']
pack = lambda n: struct.pack('>I', n)
ROOT = '/ethernet@15100000'
SWITCH = ROOT + '/mdio-bus/switch@1f'
PORTS = SWITCH + '/ethernet-ports'
DT_SHA = 'd825f5e7d551123f69943531dd8dc1915ad00c55f7c476e53dacaf5620e7185e'


def validate(before, after):
    a, b = properties(before), properties(after)
    if a['/gsw@0']['mediatek,cpuport'] != pack(5): raise ValueError('reference CPU port differs')
    if a['/gsw@0']['reset-gpios'] != a['/pinctrl@10005000']['phandle'] + pack(66) + pack(0): raise ValueError('reference reset differs')
    expected = set(a) | {SWITCH, PORTS, PORTS+'/port@5/fixed-link'} | {PORTS+'/port@'+str(n) for n in range(7)}
    if set(b) != expected: raise ValueError('unexpected DSA nodes')
    for name, props in a.items():
        actual = dict(b[name])
        if name == '/gsw@0': actual['status'] = props['status']
        if name == ROOT+'/mac@1' and 'phandle' not in props: actual.pop('phandle', None)
        if actual != props: raise ValueError('unrelated DT property changed: '+name)
    if b['/gsw@0']['status'] != b'disabled\0': raise ValueError('legacy switch still owns hardware')
    if b[SWITCH] != {'compatible':b'mediatek,mt7531\0','reg':pack(31),'reset-gpios':a['/gsw@0']['reset-gpios'],'reset-assert-us':pack(30000),'reset-deassert-us':pack(500000)}: raise ValueError('DSA MDIO/reset binding differs')
    if b[PORTS] != {'#address-cells':pack(1),'#size-cells':pack(0)}: raise ValueError('port cells differ')
    if b[PORTS+'/port@0'] != {'reg':pack(0),'label':b'lan1\0'}: raise ValueError('fitted user port differs')
    for n in (1,2,3,4,6):
        if b[PORTS+'/port@'+str(n)] != {'reg':pack(n),'status':b'disabled\0'}: raise ValueError('unproven port enabled')
    if b[PORTS+'/port@5'] != {'reg':pack(5),'ethernet':b[ROOT+'/mac@1']['phandle'],'phy-mode':b'2500base-x\0'}: raise ValueError('wrong CPU conduit/interface')
    if b[PORTS+'/port@5/fixed-link'] != {'speed':pack(2500),'full-duplex':b'','pause':b''}: raise ValueError('CPU link differs')
    if a[ROOT+'/mac@1']['phy-mode'] != b'2500base-x\0' or a[ROOT+'/mac@1/fixed-link']['speed'] != pack(2500): raise ValueError('MAC link differs')
    return {'cpu-port':5,'conduit-mac':1,'user-port':0,'user-label':'lan1','mdio-address':31,'host-interface':'2500base-x','host-speed':2500,'unfitted-or-unused-disabled-ports':[1,2,3,4,6],'legacy-switch':'disabled','reset':'preserved controller line66 flags0; native 6.12 logical low/high sequence','unrelated-properties-preserved':True,'contains-private-calibration':True,'hardware-qualified':False}


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('board','addon','output'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--fan-addon',type=Path)
    p.add_argument('--profile',type=Path,required=True)
    p.add_argument('--fan-proof',type=Path)
    p.add_argument('--dtc',required=True);a=p.parse_args()
    if a.output.exists():raise ValueError('output exists')
    raw=(a.board/'e5-reference.dtb').read_bytes();image=(a.board/'e5-reference.dtimg').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=DT_SHA:raise ValueError('unrecognized reference DT')
    if hashlib.sha256(image).hexdigest()!='a6e9071a5036dac0e059c9589967970afaad4dbd7cdee9e5e2e9692651ef3e1b':raise ValueError('unrecognized DT container')
    binding_receipt=None
    bound=raw
    if a.profile:
        bound,binding_receipt=runpy.run_path(str(BASE.parent/'common/tools/prepare-firmware-bindings.py'))['from_profile'](raw,a.profile,a.dtc)
    with tempfile.TemporaryDirectory() as t:
        src=Path(t)/'candidate.dts';out=Path(t)/'candidate.dtb';original=Path(t)/'original.dtb'
        original.write_bytes(bound)
        subprocess.run([a.dtc,'-q','-I','dtb','-O','dts','-o',str(src),str(original)],check=True)
        baseline=bound
        if a.fan_addon:
            if not a.fan_proof:raise ValueError('native fan source proof required')
            fan_tools=runpy.run_path(str(BASE/'tools/prepare-fan-dt.py'))
            cooling_proof=fan_tools['source_binding'](a.fan_proof)
            with src.open('a') as f:f.write('\n'+a.fan_addon.read_text())
            subprocess.run([a.dtc,'-q','-I','dts','-O','dtb','-o',str(out),str(src)],check=True)
            baseline=out.read_bytes()
            fan_tools['validate'](bound,baseline)
            # Freeze generated fan/PWM phandles before DSA adds a MAC reference.
            subprocess.run([a.dtc,'-q','-I','dtb','-O','dts','-o',str(src),str(out)],check=True)
        with src.open('a') as f:f.write('\n'+a.addon.read_text())
        subprocess.run([a.dtc,'-q','-I','dts','-O','dtb','-o',str(out),str(src)],check=True)
        dt=out.read_bytes();receipt=validate(baseline,dt)
        if a.fan_addon:
            receipt['fan-status']='native full-speed startup candidate; hardware remains unqualified'
            receipt['native-cooling']=cooling_proof
    size,offset=struct.unpack_from('>II',image,32)
    if image[offset:offset+size]!=raw or offset+size!=len(image):raise ValueError('DT container layout differs')
    framed=bytearray(image[:offset]+dt);struct.pack_into('>I',framed,4,len(framed));struct.pack_into('>I',framed,32,len(dt))
    a.output.mkdir(mode=0o700)
    for name,value in [('e5-dsa-candidate.dtb',dt),('e5-dsa-candidate.dtimg',framed)]:
        dest=a.output/name;dest.write_bytes(value);dest.chmod(0o600)
    receipt.update({'firmware-services':binding_receipt,'reference-dtb-sha256':DT_SHA,'addon-sha256':hashlib.sha256(a.addon.read_bytes()).hexdigest(),'artifacts':{n:hashlib.sha256((a.output/n).read_bytes()).hexdigest() for n in ('e5-dsa-candidate.dtb','e5-dsa-candidate.dtimg')}})
    (a.output/'dsa-dt.json').write_text(json.dumps(receipt,indent=2)+'\n')
