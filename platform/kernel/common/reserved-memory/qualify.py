#!/usr/bin/env python3
"""Software boot-memory admission: DT geometry, SSPM layout and checked source."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct
BASE=Path(__file__).resolve().parent
properties=runpy.run_path(str(BASE.parent/'tools/fdt.py'))['properties']
sha=lambda b:hashlib.sha256(b).hexdigest()


def cells(raw,count):
    if count not in (1,2) or len(raw)!=4*count:
        raise ValueError('reserved-memory cell encoding')
    return int.from_bytes(raw,'big')


def describe(raw):
    nodes=properties(raw)
    reserve_offset=struct.unpack_from('>I',raw,16)[0]
    if reserve_offset<40 or reserve_offset%8:raise ValueError('FDT reservation offset')
    memreserve=[]
    while reserve_offset+16<=len(raw):
        start,length=struct.unpack_from('>QQ',raw,reserve_offset);reserve_offset+=16
        if not start and not length:break
        if not length or start+length>1<<64:raise ValueError('FDT reservation overflow')
        memreserve.append({'base':start,'size':length})
    else:raise ValueError('unterminated FDT reservations')
    root=nodes['/'];parent=nodes['/reserved-memory']
    ac=cells(parent['#address-cells'],1);sc=cells(parent['#size-cells'],1)
    if ac not in (1,2) or sc not in (1,2) or parent.get('ranges')!=b'' or any(parent.get(k)!=root.get(k) for k in ('#address-cells','#size-cells')):
        raise ValueError('reserved-memory parent geometry')
    regions={};static=[]
    for path,row in nodes.items():
        if not path.startswith('/reserved-memory/') or path.count('/')!=2:
            continue
        info={'compatible':row.get('compatible',b'').rstrip(b'\0').decode(),'no-map':'no-map' in row,'enabled':row.get('status',b'okay\0') in (b'okay\0',b'ok\0')}
        if 'reg' in row:
            reg=row['reg'];stride=4*(ac+sc)
            if not reg or len(reg)%stride:raise ValueError('reserved-memory reg encoding')
            ranges=[]
            for off in range(0,len(reg),stride):
                start=cells(reg[off:off+4*ac],ac);size=cells(reg[off+4*ac:off+stride],sc)
                if not size or start+size>1<<(ac*32):raise ValueError('reserved-memory range overflow')
                ranges.append({'base':start,'size':size})
                if info['enabled']:static.append((start,start+size,path))
            info['ranges']=ranges
        elif 'size' in row:
            size=cells(row['size'],sc)
            if not size:raise ValueError('zero dynamic reservation')
            info['size']=size
            if 'alignment' in row:
                alignment=cells(row['alignment'],sc)
                if not alignment or alignment&(alignment-1):raise ValueError('reservation alignment')
                info['alignment']=alignment
            if 'alloc-ranges' in row:
                r=row['alloc-ranges'];stride=4*(ac+sc)
                if not r or len(r)%stride:raise ValueError('allocation range encoding')
                alloc=[]
                for off in range(0,len(r),stride):
                    start=cells(r[off:off+ac*4],ac);length=cells(r[off+ac*4:off+stride],sc)
                    if length<size or start+length>1<<(ac*32):raise ValueError('allocation range too small/overflow')
                    alignment=info.get('alignment',1)
                    if ((start+alignment-1)//alignment)*alignment+size>start+length:raise ValueError('aligned reservation cannot fit')
                    alloc.append({'base':start,'size':length})
                info['allocation-ranges']=alloc
        else:raise ValueError('reservation has no reg or size')
        regions[path]=info
    static.sort()
    for left,right in zip(static,static[1:]):
        if left[1]>right[0]:raise ValueError('overlapping static reservations')
    shares=[p for p,r in regions.items() if r['compatible']=='mediatek,reserve-memory-sspm_share' and r['enabled']]
    if len(shares)!=1:raise ValueError('SSPM shared reservation absent/ambiguous')
    share=regions[shares[0]]
    if not share['no-map']:raise ValueError('SSPM share requires no-map')
    devices=[(p,r) for p,r in nodes.items() if b'mediatek,sspm' in r.get('compatible',b'').split(b'\0') and r.get('status',b'okay\0') in (b'okay\0',b'ok\0')]
    if len(devices)!=1:raise ValueError('mandatory SSPM device absent/ambiguous')
    path,node=devices[0]
    if 'memory-region' in node:
        phandle=node['memory-region']
        if len(phandle)!=4 or phandle!=nodes[shares[0]].get('phandle'):raise ValueError('SSPM phandle selects another region')
    legacy=('sspm_res_ram_start','sspm_res_ram_size')
    if any(k in node for k in legacy):
        if not all(k in node and len(node[k])==4 for k in legacy):raise ValueError('malformed SSPM legacy properties')
        if share.get('ranges')!=[{'base':cells(node[legacy[0]],1),'size':cells(node[legacy[1]],1)}]:raise ValueError('legacy scalar properties disagree with reserved region')
    return {'fdt-memory-reservations':memreserve,'address-cells':ac,'size-cells':sc,'regions':regions,'sspm-device':path,'sspm-share':shares[0],'sspm-share-bytes':share.get('size',sum(r['size'] for r in share.get('ranges',[])))}


def qualify(root,dtb_name='kernel-runtime-calibration.dtb',dtimg_name='kernel-runtime-calibration.dtimg'):
    for name in (dtb_name,dtimg_name):
        if name is not None and (not isinstance(name,str) or not name or Path(name).name!=name or name in ('.','..')):
            raise ValueError('DT evidence must name a flat artifact')
    if dtb_name is None:raise ValueError('native DT evidence is mandatory')
    config=(root/'kernel.config').read_text().splitlines()
    for key in ('CONFIG_OF_RESERVED_MEM','CONFIG_MTK_TINYSYS_SSPM_SUPPORT','CONFIG_MTK_TINYSYS_SSPM_V2'):
        if key+'=y' not in config:raise ValueError('mandatory SSPM initialization disabled')
    required=0x10f000
    if not any(k+'=y' in config for k in ('CONFIG_MTK_GMO_RAM_OPTIMIZE','CONFIG_MTK_MET_MEM_ALLOC')):required+=0x400000
    raw=(root/dtb_name).read_bytes();dt=describe(raw)
    if dt['sspm-share-bytes']<required:raise ValueError('SSPM shared region smaller than compiled layout')
    if dtimg_name is not None:
        image=(root/dtimg_name).read_bytes()
        if len(image)<64:raise ValueError('DT table truncated')
        magic,total,header,entry,count,offset,page,version=struct.unpack_from('>8I',image)
        if (magic,total,header,entry,count,offset,page,version)!=(0xd7b7ab1e,len(image),32,32,1,32,2048,0):raise ValueError('unsupported boot DT table')
        size,start,*unused=struct.unpack_from('>8I',image,32)
        if any(unused) or start!=64 or size!=len(raw) or image[start:]!=raw:raise ValueError('boot DT representation differs')
    lock=json.loads((BASE/'source.lock.json').read_text());source=json.loads((root/'sspm-source.json').read_text())
    if source!={'version':1,'fix':'sspm-checked-shared-memory-v1','files':lock['files'],'mandatory-power-management-retained':True,'hardware-qualified':False}:raise ValueError('checked SSPM source proof differs')
    tests=(root/'sspm-regression-tests.txt').read_text()
    if tests!='SSPM actual routines: 57 model scenarios passed; mandatory PM retained; no hardware claim\nSource guards, failed-getter control, probe propagation and undersize mutation: PASS\n':raise ValueError('SSPM regression receipt differs')
    names=['Image.gz','kernel.config',dtb_name]+([dtimg_name] if dtimg_name is not None else [])+['sspm-source.json','sspm-regression-tests.txt']
    result={'version':1,'fix':'sspm-checked-shared-memory-v1','artifacts':{n:sha((root/n).read_bytes()) for n in names},'dt':dt,'sspm-layout-bytes':required,'source-lock-sha256':sha((BASE/'source.lock.json').read_bytes()),'software-qualified':True,'hardware-qualified':False}
    if dtimg_name is None:
        result.update({'scope':'Native DT and SSPM source/layout only; no boot-container admission','boot-container-qualified':False})
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--artifacts',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--dtb',default='kernel-runtime-calibration.dtb')
    group=p.add_mutually_exclusive_group();group.add_argument('--dtimg',default='kernel-runtime-calibration.dtimg');group.add_argument('--no-dt-container',action='store_true')
    a=p.parse_args()
    if a.output.exists():raise ValueError('boot memory receipt already exists')
    a.output.write_text(json.dumps(qualify(a.artifacts,a.dtb,None if a.no_dt_container else a.dtimg),indent=2)+'\n')
