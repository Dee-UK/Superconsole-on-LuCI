#!/usr/bin/env python3
"""Prepare the native MMC SoC profile/resource contract in a fresh pinned source."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
NAME = 'drivers/mmc/host/mtk-sd.c'
BINDING = 'Documentation/devicetree/bindings/mmc/mtk-sd.yaml'
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def once(text, old, new):
    if text.count(old)!=1:raise ValueError('native MMC source anchor differs')
    return text.replace(old,new,1)


def transform(raw, verify=True):
    lock=json.loads((BASE/'source.lock.json').read_text())
    profile=json.loads((BASE/'mt6880-profile.json').read_text())
    if verify and (sha(raw)!=lock['before'] or
            sha((BASE/'mt6880-profile.json').read_bytes())!=lock['profile-sha256'] or
            sha((BASE/'resources.inc').read_bytes())!=lock['resource-helper-sha256']):
        raise ValueError('native MMC source/profile/helper differs')
    text=raw.decode()
    descriptor='static const struct mtk_mmc_compatible mt6880_compat = {\n'
    for key,value in profile['native-fields'].items():
        if isinstance(value,bool):value='true' if value else 'false'
        descriptor+='\t.'+key+' = '+str(value)+',\n'
    descriptor+='};\n\n'
    text=once(text,'\tbool use_internal_cd;\n','\tbool use_internal_cd;\n\tbool needs_top_base;\n')
    anchor='static const struct of_device_id msdc_of_ids[] = {'
    aliases=''.join('\n\t{ .compatible = "'+name+'", .data = &mt6880_compat },'
                    for name in profile['native-compatibles'])
    text=once(text,anchor,descriptor+anchor+aliases)
    text=once(text,'\thost->dev_comp = of_device_get_match_data(&pdev->dev);\n','')
    text=once(text,'\thost = mmc_priv(mmc);\n\tret = mmc_of_parse(mmc);',
        '\thost = mmc_priv(mmc);\n\thost->dev_comp = of_device_get_match_data(&pdev->dev);\n\tif (!host->dev_comp)\n\t\treturn -ENODEV;\n\tret = mmc_of_parse(mmc);')
    old='''\tres = platform_get_resource(pdev, IORESOURCE_MEM, 1);
\tif (res) {
\t\thost->top_base = devm_ioremap_resource(&pdev->dev, res);
\t\tif (IS_ERR(host->top_base))
\t\t\thost->top_base = NULL;
\t}
'''
    text=once(text,old,'\tret = msdc_map_top(pdev, host);\n\tif (ret)\n\t\treturn ret;\n')
    # The original probe's resource local is obsolete; leave other routines intact.
    head='static int msdc_drv_probe(struct platform_device *pdev)\n{'
    start=text.index(head);end=text.index('\n}\n',start)+3
    probe=text[start:end]
    probe=once(probe,'\tstruct resource *res;\n','')
    probe=once(probe,'\tret = msdc_of_clock_parse(pdev, host);',
        '\tret = msdc_request_vcore(&pdev->dev);\n\tif (ret)\n\t\treturn ret;\n\n\tret = msdc_of_clock_parse(pdev, host);')
    text=text[:start]+probe+text[end:]
    text=once(text,head,(BASE/'resources.inc').read_text()+'\n'+head)
    result=text.encode()
    if verify and sha(result)!=lock['after']:raise ValueError('native MMC postimage differs')
    return result


def prepare(tree, receipt):
    path=tree/NAME
    binding=tree/BINDING
    if receipt.exists() or any(p.is_symlink() for f in [path,binding] for p in [f,*f.parents]):
        raise ValueError('existing evidence or source symlink')
    raw=path.read_bytes();result=transform(raw)
    before=binding.read_bytes();after=transform_binding(before)
    # Both complete source preimages are checked before any write.
    path.write_bytes(result);binding.write_bytes(after)
    receipt.write_text(json.dumps({'version':2,'source':NAME,'before':sha(raw),'after':sha(result),
        'profile-sha256':sha((BASE/'mt6880-profile.json').read_bytes()),
        'resource-helper-sha256':sha((BASE/'resources.inc').read_bytes()),
        'binding':{'source':BINDING,'before':sha(before),'after':sha(after),
                   'complete-DT-schema-validation-claimed':False},
        'scope':'Native SoC descriptor, required TOP/defer propagation and declared regulator lifetime request; no firmware or hardware admission',
        'hardware-qualified':False},indent=2)+'\n')


def transform_binding(raw, verify=True):
    lock=json.loads((BASE/'source.lock.json').read_text())
    if verify:
        if sha(raw)!=lock['binding']['before']:raise ValueError('native MMC binding preimage differs')
        for name,value in lock['binding']['owned-snippets'].items():
            if sha((BASE/name).read_bytes())!=value:raise ValueError('native MMC binding helper differs')
    text=raw.decode()
    for spaces in [10,12]:
        old='\n'+' '*spaces+'- mediatek,mt6779-mmc\n'
        text=once(text,old,old+''.join(' '*spaces+'- '+name+'\n' for name in ['mediatek,mt6880-mmc','mediatek,mt6890-mmc']))
    text=once(text,'top base register (required for MT8183).','top base register (required for MT6880, MT6890 and MT8183).')
    text=once(text,'  resets:\n',(BASE/'binding-properties.inc').read_text()+'  resets:\n')
    text=once(text,'  - vmmc-supply\n  - vqmmc-supply\n','')
    text=once(text,'allOf:\n  - $ref: mmc-controller.yaml#\n',
        'dependencies:\n  req-vcore: [dvfsrc-vcore-supply]\n  dvfsrc-vcore-supply: [req-vcore]\n\nallOf:\n  - $ref: mmc-controller.yaml#\n'+(BASE/'binding-conditions.inc').read_text())
    result=text.encode()
    if verify and sha(result)!=lock['binding']['after']:raise ValueError('native MMC binding postimage differs')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True)
    a=p.parse_args();prepare(a.tree,a.receipt)
