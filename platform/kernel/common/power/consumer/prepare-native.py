#!/usr/bin/env python3
"""Select the same owned genpd consumer in either modern kernel family, default off."""
import argparse
import hashlib
import json
from pathlib import Path

BASE=Path(__file__).resolve().parent
SOURCE='drivers/pmdomain/mediatek/mtk-genpd-consumer.c'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
OPTION='''
config MTK_GENPD_CONSUMER
	bool "MediaTek explicit power-domain lifetime consumers"
	depends on OF && PM_GENERIC_DOMAINS
	help
	  Hold a native runtime-PM reference for each explicitly enabled DT domain
	  consumer. This is a selectable hardware retention requirement, not a
	  blanket power-domain bypass. Unselected inherited consumers must remain
	  disabled. Complete functional consumer and system-sleep qualification
	  remains independent.

'''


def prepare(tree,soc,receipt):
    lock=json.loads((BASE/'native-source.lock.json').read_text())
    if receipt.exists() or (tree/SOURCE).exists():raise ValueError('native consumer or evidence exists')
    if soc not in lock['families']:raise ValueError('unsupported native consumer source family')
    data={}
    for name,value in lock['owned-source'].items():
        raw=(BASE/name).read_bytes()
        if sha(raw)!=value:raise ValueError('native consumer owned source differs')
        data[name]=raw
    output=data['native-prefix.inc']+data['lifecycle.inc']+data['native-suffix.inc']
    if sha(output)!=lock['generated-source-sha256']:raise ValueError('native consumer composition differs')
    changes=[];writes={SOURCE:output}
    for name,value in lock['families'][soc].items():
        path=tree/name
        if any(p.is_symlink() for p in [path,*path.parents]):raise ValueError('native consumer source symlink')
        raw=path.read_bytes()
        if sha(raw)!=value:raise ValueError('native consumer Kbuild source differs: '+name)
        text=raw.decode()
        if name.endswith('/Kconfig'):
            if text.count('\nendmenu\n')!=1:raise ValueError('native PM domain menu differs')
            result=text.replace('\nendmenu\n',OPTION+'endmenu\n').encode()
        else:
            result=raw+b'\nobj-$(CONFIG_MTK_GENPD_CONSUMER) += mtk-genpd-consumer.o\n'
        writes[name]=result;changes.append({'path':name,'before':sha(raw),'after':sha(result)})
    target=tree/SOURCE
    if any(p.is_symlink() for p in [target,*target.parents]):raise ValueError('native consumer destination symlink')
    for name,raw in writes.items():(tree/name).write_bytes(raw)
    receipt.write_text(json.dumps({'version':1,'soc':soc,'owned-common-source':SOURCE,
        'owned-common-source-sha256':sha(output),'changes':changes,
        'config-symbol':'CONFIG_MTK_GENPD_CONSUMER','default-selected':False,
        'dt-selection-required':True,'system-suspend-qualified':False,'hardware-qualified':False},indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree',type=Path,required=True);p.add_argument('--soc',required=True)
    p.add_argument('--receipt',type=Path,required=True)
    a=p.parse_args();prepare(a.tree,a.soc,a.receipt)
