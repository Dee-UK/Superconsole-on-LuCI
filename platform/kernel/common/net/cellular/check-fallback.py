#!/usr/bin/env python3
"""Run actual retained/repaired MED RX code against bounded driver fixtures."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

BASE=Path(__file__).resolve().parent
API=runpy.run_path(str(BASE/'prepare-software-fallback.py'))


def check(source,out,sanitize=True):
    if out.exists():raise ValueError('preserve existing cellular RX evidence')
    lock=json.loads((BASE/'software-fallback-source.lock.json').read_text());raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=lock['source-before-sha256']:raise ValueError('unreviewed native RX source')
    before=API['function'](raw.decode());after=API['corrected'](before)
    mutants=[before,after.replace('if (ppe_result) {','if (1) {'),
        after.replace('if (ppe_result) {','if (0) {'),
        after.replace('if (ret < 0)\n\t\t\treturn ret;','if (0)\n\t\t\treturn ret;'),
        after.replace('dev_kfree_skb_any(new_skb);','(void)new_skb;'),
        after.replace('cur_skb->skb = NULL;','(void)cur_skb;')]
    if len(set([after,*mutants]))!=7:raise ValueError('native RX mutation anchors differ')
    template=(BASE/'fallback-model.c').read_text();results={};preserved={}
    profiles={'legacy-med':['-DCONFIG_HW_NAT=1'],'legacy-med-ethpdu':['-DCONFIG_HW_NAT=1','-D_DPMAIF_GEN98_CODA_V2=1'],'native-no-legacy-owner':[]}
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        for name,flags in profiles.items():
            c=root/(name+'.c');binary=root/name;c.write_text(template.replace('@@ACTUAL_ROUTINE@@',after))
            command=['cc','-std=gnu11','-Wall','-Wextra','-Werror',*(['-fsanitize=address,undefined'] if sanitize else []),*flags,str(c),'-o',str(binary)]
            compilation=subprocess.run(command,capture_output=True,text=True)
            if compilation.returncode:raise ValueError('fixture compiler failed: '+compilation.stderr)
            r=subprocess.run([str(binary)],capture_output=True,text=True)
            if r.returncode or r.stdout!='PASS 4032 actual native MED RX ownership/fallback cases\n':raise ValueError(name+': '+r.stdout+r.stderr)
            results[name]=4032
        # Execute the original routine where ownership already was correct.
        # A bound legacy hook overrides the default; no-HNAT compiles it out.
        for name,flags in profiles.items():
            count=4032 if not flags else 3024
            c=root/('original-'+name+'.c');binary=root/('original-'+name)
            c.write_text(template.replace('@@ACTUAL_ROUTINE@@',before))
            compilation=subprocess.run(['cc','-std=gnu11','-Wall','-Wextra','-Werror',
                *(['-fsanitize=address,undefined'] if sanitize else []),*flags,
                *(['-DFIRST_OWNER=1'] if flags else []),str(c),'-o',str(binary)],capture_output=True,text=True)
            if compilation.returncode:raise ValueError('original fixture compiler failed: '+compilation.stderr)
            r=subprocess.run([str(binary)],capture_output=True,text=True)
            if r.returncode or r.stdout!=f'PASS {count} actual native MED RX ownership/fallback cases\n':raise ValueError('changed existing owner context: '+r.stdout+r.stderr)
            preserved[name]=count
        for index,body in enumerate(mutants):
            c=root/f'mutant{index}.c';binary=root/f'mutant{index}';c.write_text(template.replace('@@ACTUAL_ROUTINE@@',body))
            compilation=subprocess.run(['cc','-std=gnu11','-DCONFIG_HW_NAT=1',str(c),'-o',str(binary)],capture_output=True,text=True)
            if compilation.returncode:raise ValueError('mutation compiler failed: '+compilation.stderr)
            if subprocess.run([str(binary)],capture_output=True).returncode==0:raise ValueError('unsafe RX ownership mutation admitted')
    result={'version':1,'status':'NATIVE_RX_SOFTWARE_FALLBACK_PASS','source-before-sha256':lock['source-before-sha256'],
        'function-after-sha256':lock['function-after-sha256'],'actual-routine-cases':sum(results.values())+sum(preserved.values()),
        'corrected-profiles':results,'preserved-original-contexts':preserved,
        'original-missing-hook-defect-reproduced':True,'unsafe-mutations-rejected':len(mutants),'sanitizers':sanitize,
        'modeled-boundaries':['skb storage/metadata','queue admission','buffer replenishment','descriptor recycle','optional callback ownership','logging'],
        'wire-layout-or-DMA-qualified':False,'legacy-HNAT-owner-added':False,'hardware-qualified':False,'deployment-authorised':False}
    out.write_text(json.dumps(result,indent=2)+'\n')
    print('PASS 22176 actual native RX cases; original missing-hook defect and five unsafe ownership mutations rejected')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--no-sanitize',action='store_true');a=p.parse_args()
    check(a.reference,a.out,not a.no_sanitize)
