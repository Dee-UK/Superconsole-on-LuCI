#!/usr/bin/env python3
"""Exercise actual prepared native MMC profile and resource functions offline."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

BASE=Path(__file__).resolve().parent
PREP=runpy.run_path(str(BASE/'prepare.py'))


def block(text,head,end):
    if text.count(head)!=1:raise ValueError('ambiguous native MMC model source')
    start=text.index(head);stop=text.index(end,start)+len(end)
    return text[start:stop]


def check(reference=None,stock=None,sanitize=True):
    profile=json.loads((BASE/'mt6880-profile.json').read_text())
    lock=json.loads((BASE/'source.lock.json').read_text())
    if stock:
        raw=stock.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=profile['source-stock-mmc-sha256']:
            raise ValueError('stock MMC hardware evidence differs')
        for chip in ['mt6880','mt6890']:
            descriptor=block(raw.decode(),'static const struct mtk_mmc_compatible '+chip+'_compat = {','\n};')
            for field,value in profile['native-fields'].items():
                if field in ['recheck_sdio_irq','use_internal_cd','needs_top_base']:continue
                value='OFFSET_MSDC_PAD_TUNE0' if field=='pad_tune_reg' else str(value).lower()
                if '\t.'+field+' = '+value+',' not in descriptor:
                    raise ValueError('native MMC field differs from stock evidence')
    if reference:
        prepared=PREP['transform'](reference.read_bytes()).decode()
        record=block(prepared,'struct mtk_mmc_compatible {','\n};')
        descriptor=block(prepared,'static const struct mtk_mmc_compatible mt6880_compat = {','\n};')
        probe=block(prepared,'static int msdc_drv_probe(struct platform_device *pdev)','\n}\n')
        if not probe.index('msdc_request_vcore')<probe.index('msdc_of_clock_parse'):
            raise ValueError('voltage request must precede clock acquisition')
    else:
        record='struct mtk_mmc_compatible { u8 clk_div_bits; bool recheck_sdio_irq, hs400_tune; u32 pad_tune_reg; bool async_fifo, data_tune, busy_check, stop_clk_fix, enhance_rx, support_64g, use_internal_cd, needs_top_base; };'
        descriptor='static const struct mtk_mmc_compatible mt6880_compat = {'+''.join(
            '.'+k+'='+str(v).lower()+',' for k,v in profile['native-fields'].items())+'};'
        descriptor=descriptor.replace('msdc_pad_tune0','MSDC_PAD_TUNE0')
    native=(BASE/'resources.inc').read_text()
    if hashlib.sha256(native.encode()).hexdigest()!=lock['resource-helper-sha256']:
        raise ValueError('native MMC helper differs')
    exercise(record,descriptor,native,sanitize)
    return {'version':1,'cases':1745,'mutations-refused':4,'sanitizers':sanitize,
        'native-preimage-transformed':reference is not None,'stock-source-checked':stock is not None,
        'before':lock['before'],'after':lock['after'],'hardware-qualified':False}


def exercise(record,descriptor,native,sanitize):
    mutations=[(descriptor,native),
        (descriptor.replace('.support_64g = true','.support_64g = false').replace('.support_64g=true','.support_64g=false'),native),
        (descriptor.replace('.needs_top_base = true','.needs_top_base = false').replace('.needs_top_base=true','.needs_top_base=false'),native),
        (descriptor,native.replace('return PTR_ERR(host->top_base);','return 0;')),
        (descriptor,native.replace('return dev_err_probe(dev, ret, "Core voltage request failed\\n");','return 0;'))]
    if len(set(mutations))!=5:raise ValueError('native MMC mutation context differs')
    template=(BASE/'native-model.c').read_text()
    with tempfile.TemporaryDirectory() as tmp:
        for i,(desc,body) in enumerate(mutations):
            path,exe=Path(tmp)/'model.c',Path(tmp)/'model'
            path.write_text(template.replace('@@PROFILE@@',record+'\n'+desc).replace('@@NATIVE@@',body))
            subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror',
                *(['-fsanitize=address,undefined'] if sanitize else []),str(path),'-o',str(exe)],check=True)
            result=subprocess.run([str(exe)],capture_output=True,text=True)
            if i==0:
                if result.returncode:raise ValueError(result.stderr)
                print(result.stdout.strip())
            elif result.returncode==0:raise ValueError('unsafe native MMC mutation admitted')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference',type=Path);p.add_argument('--stock-reference',type=Path)
    p.add_argument('--out',type=Path);p.add_argument('--no-sanitize',action='store_true');a=p.parse_args()
    if a.out and a.out.exists():raise ValueError('preserve native MMC evidence')
    result=check(a.reference,a.stock_reference,not a.no_sanitize)
    if a.out:a.out.write_text(json.dumps(result,indent=2)+'\n')
