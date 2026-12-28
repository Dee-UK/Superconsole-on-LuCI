#!/usr/bin/env python3
"""Build upstream nft module objects with a private namespace reference only."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess

BASE=Path(__file__).resolve().parent
LEGACY=BASE.parent
COMMON=LEGACY.parent/'common'
IMAGE=runpy.run_path(str(LEGACY/'tools/inspect-image.py'))
KERNEL=runpy.run_path(str(LEGACY/'tools/inspect-exports.py'))
ELF=runpy.run_path(str(COMMON/'tools/verify-cohort.py'))
EXPORTS=runpy.run_path(str(COMMON/'tools/module-exports.py'))
PREPARE=runpy.run_path(str(BASE/'prepare-namespace.py'))
sha=lambda raw:hashlib.sha256(raw).hexdigest()


def imports(raw):
    ELF['sections'](raw)
    off=struct.unpack_from('<Q',raw,40)[0];step,count=struct.unpack_from('<HH',raw,58)
    headers=[struct.unpack_from('<IIQQQQIIQQ',raw,off+i*step) for i in range(count)]
    tables=[h for h in headers if h[1]==2]
    if len(tables)!=1:raise ValueError('one object symbol table required')
    t=tables[0]
    if t[9]!=24 or t[5]%24 or t[6]>=count or headers[t[6]][1]!=3:raise ValueError('bad native object symbol table')
    s=headers[t[6]];strings=raw[s[4]:s[4]+s[5]];names=[]
    for p in range(t[4],t[4]+t[5],24):
        n,flags,other,index,value,size=struct.unpack_from('<IBBHQQ',raw,p)
        if index or flags>>4 not in [1,2]:continue
        end=strings.find(b'\0',n)
        if n>=len(strings) or end<0:raise ValueError('unbounded object import')
        name=strings[n:end].decode('ascii')
        if not re.fullmatch('[A-Za-z_][A-Za-z_0-9.]*',name) or name in names:raise ValueError('ambiguous object import')
        names.append(name)
    return sorted(names)


def run(command,log,cwd=None,expected=True):
    with log.open('wb') as output:r=subprocess.run(command,cwd=cwd,stdout=output,stderr=subprocess.STDOUT,timeout=300)
    if expected and r.returncode:raise ValueError('native compiler step failed; preserve '+str(log))
    return r.returncode


def main(a):
    k=a.source.resolve();out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    image=a.image.read_bytes();reference=json.loads((LEGACY/'reference.lock.json').read_text())
    IMAGE['inspect'](image,reference['kernel']);original,stock=IMAGE['config_from_image'](image)
    if stock.get('CONFIG_MODULES')!='y' or stock.get('CONFIG_MODVERSIONS')!='n':raise ValueError('retained extension mode differs')
    lock=json.loads((BASE/'namespace-source.lock.json').read_text())
    prepared=PREPARE['prepare'](k,lock);(out/'namespace-source.json').write_text(json.dumps(prepared,indent=2)+'\n')
    (k/'.config').write_bytes(original);(out/'stock.config').write_bytes(original)
    configure=[str(k/'scripts/config'),'--file',str(k/'.config')]
    for name in ['NF_TABLES']:configure+=['-m',name]
    for name in ['NF_TABLES_INET','NF_TABLES_IPV4','NF_TABLES_IPV6']:configure+=['-e',name]
    run(configure,out/'select.log')
    make=['make','-C',str(k),'ARCH=arm64','HOSTCC=cc','CC=cc','LD=ld']
    run(make+['olddefconfig','prepare'],out/'prepare.log')
    cfg=(k/'.config').read_bytes();(out/'native-reference.config').write_bytes(cfg)
    text=cfg.decode()
    if 'CONFIG_NF_TABLES=m\n' not in text or 'CONFIG_MODULES=y\n' not in text:raise ValueError('native nft object configuration absent')
    run(make+['-j'+str(a.jobs),'KCFLAGS=-DSC_NFT_STOCK_54_REFERENCE','net/netfilter/nf_tables.o'],out/'core-compile.log')
    compiled=k/'net/netfilter/nf_tables.o'
    # Kbuild's aggregate .o retains one section per export. Use the unmodified
    # upstream module linker scripts to group them; do not invent an envelope,
    # rewrite symbols or manufacture CRCs/vermagic for the retained kernel.
    scripts=['scripts/module-common.lds','arch/arm64/kernel/module.lds']
    run(['ld','-r',*sum((['-T',s] for s in scripts),[]),str(compiled),
        '-o',str(out/'nf_tables.reference.o')],out/'export-grouping.log',cwd=k)
    core=(out/'nf_tables.reference.o').read_bytes();exported=EXPORTS['exports'](core)
    if 'sc_nft_pernet' not in exported:raise ValueError('module-private namespace provider absent')
    cases={}
    for name,flags,message in [('stock',['SC_NFT_STOCK_54_REFERENCE'],None),
                               ('native',['SC_NFT_NATIVE_REFERENCE'],None),
                               ('neither',[],'Namespace ABI profile must be selected explicitly'),
                               ('both',['SC_NFT_STOCK_54_REFERENCE','SC_NFT_NATIVE_REFERENCE'],'Select exactly one namespace ABI profile')]:
        leaf=out/('probe-'+name);leaf.mkdir();shutil.copyfile(BASE/'namespace-probe.c',leaf/'sc_nft_probe.c')
        (leaf/'Makefile').write_text('obj-m := sc_nft_probe.o\n')
        rc=run(make+['M='+str(leaf),'KCFLAGS='+' '.join('-D'+f for f in flags),'sc_nft_probe.o'],out/('probe-'+name+'.log'),expected=False)
        if message:
            if rc==0 or message not in (out/('probe-'+name+'.log')).read_text():raise ValueError('wrong explicit profile refusal: '+name)
            cases[name]={'compiled':False,'expected-refusal':message};continue
        if rc:raise ValueError('native profile compile failed: '+name)
        raw=(leaf/'sc_nft_probe.o').read_bytes();sections=ELF['sections'](raw)
        layout=struct.unpack('<7Q',sections['.sc_nft_layout'])
        wanted=3072 if name=='stock' else layout[-1]
        words=struct.unpack('<'+'I'*(len(sections['.text'])//4),sections['.text'])
        if not any(w&0xffc00000==0xf9400000 and ((w>>5)&31)==0 and ((w>>10)&4095)*8==wanted for w in words):
            raise ValueError('compiled generic pointer load does not match explicit profile')
        cases[name]={'compiled':True,'private-state-bytes':layout[0],'pernet-descriptor-bytes':layout[1],
            'pernet-init-exit-id-size-offsets':list(layout[2:6]),'native-reference-net-gen-offset':layout[-1],
            'compiled-generic-pointer-load-offset':wanted,'object-sha256':sha(raw)}
    provider=a.provider.read_bytes();pin=json.loads((LEGACY/'nft-reference.lock.json').read_text())['provider']
    if sha(provider)!=pin['sha256']:raise ValueError('wrong retained nfnetlink provider')
    names=imports(core);native=KERNEL['inspect'](image,names);provided=EXPORTS['exports'](provider)
    resolution={n:('retained-kernel' if native['selected-api'][n]['status']=='native-export-observed'
        else 'stock-nfnetlink' if n in provided else 'module-envelope' if n=='__this_module' else 'not-observed') for n in names}
    if (k/'arch/arm64/boot/Image').exists():raise ValueError('unexpected replacement Image in module reference')
    result={'version':1,'scope':'Reconstructed upstream module-object compiler reference; complete target admission refused',
        'source-lock-sha256':sha((BASE/'namespace-source.lock.json').read_bytes()),
        'kernel-image-sha256':sha(image),'core-object-sha256':sha(core),'core-native-exports':len(exported),
        'pre-grouping-core-object-sha256':sha(compiled.read_bytes()),
        'upstream-export-grouping-scripts':{name:sha((k/name).read_bytes()) for name in scripts},
        'embedded-stock-config-sha256':sha(original),'native-reference-config-sha256':sha(cfg),
        'namespace-source-proof':'namespace-source.json','profile-compiler-cases':cases,
        'core-import-reference':resolution,'unclosed-imports':[n for n in names if resolution[n]=='not-observed'],
        'complete-vendor-generated-headers-qualified':False,'module-envelope-produced':False,
        'packet-ABI-qualified':False,'NAT-qualified':False,'full-fw4-qualified':False,
        'kernel-Image-built':False,'module-loaded':False,'new-module-admission':False,'hardware-accessed':False,
        'remaining':['Recover later set/concat/private-namespace/device/owner source stages and exact adapted module envelopes',
            'Remaining active packet, trace, IPv6 FIB/ECMP and vendor-flow ABI qualification','Actual fw4 generated rule and runtime coverage']}
    (out/'legacy-nft-source-compiler.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['source','image','provider','out']:p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--jobs',type=int,default=2);a=p.parse_args()
    if not 1<=a.jobs<=3:raise ValueError('bounded native compilation jobs required')
    main(a)
