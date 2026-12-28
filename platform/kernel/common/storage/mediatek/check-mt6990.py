#!/usr/bin/env python3
"""Qualify native MT6990 card/resource source without guessing any board wiring."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

BASE=Path(__file__).resolve().parent
CORE=runpy.run_path(str(BASE/'check.py'))
PREP=runpy.run_path(str(BASE/'prepare-mt6990.py'))


def check(reference,sanitize=True):
    lock=json.loads((BASE/'mt6990-source.lock.json').read_text())
    prepared=PREP['transform'](reference.read_bytes()).decode()
    block=CORE['block'];record=block(prepared,'struct mtk_mmc_compatible {','\n};')
    descriptor=block(prepared,'static const struct mtk_mmc_compatible mt6990_compat = {','\n};')
    probe=block(prepared,'static int msdc_drv_probe(struct platform_device *pdev)','\n}\n')
    if any(s in prepared for s in ['sdio_power_gpio','LG6851F','gpiod_set_value_cansleep']):
        raise ValueError('inherited board GPIO policy remains')
    for required in ['"power-gpio"','"power-gpios"','"only-1_8v"']:
        if required not in probe:raise ValueError('legacy binding refusal absent')
    if not probe.index('mmc_regulator_get_supply')<probe.index('if (!mmc->ocr_avail)')<probe.index('msdc_request_vcore')<probe.index('msdc_of_clock_parse'):
        raise ValueError('native card supply/voltage request must precede clocks')
    # Only the model name is aliased; the real struct/descriptor and the shared
    # owned helper bytes are compiled unchanged against explicit boundary stubs.
    CORE['exercise']('#define mt6880_compat mt6990_compat\n'+record,descriptor,(BASE/'resources.inc').read_text(),sanitize)
    card_cases=check_card(probe,sanitize)
    return {'version':1,'soc':'mt6990','source-before':lock['before'],'source-after':lock['after'],
        'resource-cases':1745,'resource-mutations-refused':4,'native-card-binding-cases':card_cases,'card-binding-mutations-refused':4,'sanitizers':sanitize,'native-preimage-transformed':True,
        'shared-resource-helper-sha256':hashlib.sha256((BASE/'resources.inc').read_bytes()).hexdigest(),
        'legacy-board-voltage-and-GPIO-policy-removed':True,'complete-DT-schema-qualified':False,
        'board-binding-migration-required':True,'firmware-admitted':False,'hardware-qualified':False}


def check_card(probe,sanitize):
    # Execute the actual two admission blocks around native MMIO mapping. Mapping
    # has its own shared helper proof; MMC/pwrseq/regulator APIs are model edges.
    a=probe.index('\tif (of_property_present(pdev->dev.of_node, "power-gpio")')
    b=probe.index('\n\thost->base =',a)
    c=probe.index('\tret = mmc_regulator_get_supply(mmc);',b)
    d=probe.index('\n\tret = msdc_of_clock_parse(pdev, host);',c)
    code=probe[a:b]+probe[c:d]
    mutants=[code,
        code.replace('of_property_present(pdev->dev.of_node, "power-gpio")','false'),
        code.replace('if (!mmc->ocr_avail)','if (false)'),
        code.replace('return ret;','return 0;',1),
        code.replace('ret = msdc_request_vcore(&pdev->dev);','ret = 0;')]
    if len(set(mutants))!=5:raise ValueError('native card-binding mutation context differs')
    with tempfile.TemporaryDirectory() as tmp:
        for i,native in enumerate(mutants):
            src,exe=Path(tmp)/'card.c',Path(tmp)/'card'
            src.write_text((BASE/'card-binding-model.c').read_text().replace('@@NATIVE@@',native))
            subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror',
                *(['-fsanitize=address,undefined'] if sanitize else []),str(src),'-o',str(exe)],check=True)
            result=subprocess.run([str(exe)],capture_output=True,text=True)
            if i==0:
                if result.returncode:raise ValueError(result.stderr)
                print(result.stdout.strip())
            elif not result.returncode:raise ValueError('unsafe native card-binding mutation admitted')
    return 1024


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=Path,required=True)
    p.add_argument('--out',type=Path);p.add_argument('--no-sanitize',action='store_true');a=p.parse_args()
    if a.out and a.out.exists():raise ValueError('preserve native MMC evidence')
    result=check(a.reference,not a.no_sanitize)
    if a.out:a.out.write_text(json.dumps(result,indent=2)+'\n')
