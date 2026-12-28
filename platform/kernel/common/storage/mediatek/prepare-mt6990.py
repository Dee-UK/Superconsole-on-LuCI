#!/usr/bin/env python3
"""Remove inherited board policy from the native MT6990 MMC source candidate."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

BASE=Path(__file__).resolve().parent
CORE=runpy.run_path(str(BASE/'prepare.py'))
once=CORE['once']
NAME='drivers/mmc/host/mtk-sd.c'
BINDING='Documentation/devicetree/bindings/mmc/mtk-sd.yaml'
sha=lambda raw:hashlib.sha256(raw).hexdigest()


def transform(raw,verify=True):
    lock=json.loads((BASE/'mt6990-source.lock.json').read_text())
    if verify and (sha(raw)!=lock['before'] or sha((BASE/'resources.inc').read_bytes())!=lock['resource-helper-sha256']):
        raise ValueError('native MT6990 MMC source/helper differs')
    text=raw.decode()
    text=once(text,'\tstruct gpio_desc *sdio_power_gpio;\n','')
    a=text.index('\t/* The LG6851F board has fixed rails; preserve the MT6990 SDK OCR. */')
    b=text.index('\n\tret = mmc_regulator_get_supply(mmc);',a)
    text=text[:a]+text[b:]
    a=text.index('\t/* Scope the retained power-gpio contract to this board\'s SDIO host.')
    b=text.index('\n\tret = msdc_of_clock_parse(pdev, host);',a)
    text=text[:a]+'''\t/* Rails and card reset/power sequence are native DT providers. */
\tret = msdc_request_vcore(&pdev->dev);
\tif (ret)
\t\treturn ret;
'''+text[b:]
    text=once(text,'''\t\tif (host->sdio_power_gpio) {
\t\t\tmsdc_init_hw(host);
\t\t\tgpiod_set_value_cansleep(host->sdio_power_gpio, 1);
\t\t}
''','')
    text=once(text,'''\t\tif (host->sdio_power_gpio)
\t\t\tgpiod_set_value_cansleep(host->sdio_power_gpio, 0);
''','')
    text=once(text,'''\thost->dev_comp = of_device_get_match_data(&pdev->dev);

\tif (host->dev_comp->needs_top_base) {
\t\thost->top_base = devm_platform_ioremap_resource(pdev, 1);
\t\tif (IS_ERR(host->top_base))
\t\t\treturn PTR_ERR(host->top_base);
\t}
''','''\thost->dev_comp = of_device_get_match_data(&pdev->dev);
\tif (!host->dev_comp)
\t\treturn -ENODEV;
\tret = msdc_map_top(pdev, host);
\tif (ret)
\t\treturn ret;
''')
    head='static int msdc_drv_probe(struct platform_device *pdev)\n{'
    text=once(text,head,(BASE/'resources.inc').read_text()+'\n'+head)
    # Native mmc_of_parse owns pwrseq and native regulators own OCR/rail switching.
    # Refuse inherited ambiguous wiring instead of toggling guessed GPIOs.
    text=once(text,'\tret = mmc_of_parse(mmc);', '''\tif (of_property_present(pdev->dev.of_node, "power-gpio") ||
\t    of_property_present(pdev->dev.of_node, "power-gpios") ||
\t    of_property_present(pdev->dev.of_node, "only-1_8v"))
\t\treturn dev_err_probe(&pdev->dev, -EINVAL,
\t\t\t"Use native MMC supplies and power-sequence bindings\\n");
\tret = mmc_of_parse(mmc);''')
    text=once(text,'\tret = mmc_regulator_get_supply(mmc);\n\tif (ret)\n\t\treturn ret;\n',
        '\tret = mmc_regulator_get_supply(mmc);\n\tif (ret)\n\t\treturn ret;\n\tif (!mmc->ocr_avail)\n\t\treturn dev_err_probe(&pdev->dev, -EINVAL, "Native MMC card voltage supply required\\n");\n')
    result=text.encode()
    if verify and sha(result)!=lock['after']:raise ValueError('native MT6990 MMC postimage differs')
    return result


def prepare(tree,receipt):
    p=tree/NAME
    if receipt.exists() or any(n.is_symlink() for n in [p,*p.parents]):raise ValueError('existing evidence or source symlink')
    binding=tree/BINDING
    if any(n.is_symlink() for n in [binding,*binding.parents]):raise ValueError('binding source symlink')
    raw=p.read_bytes();out=transform(raw)
    original=binding.read_bytes();updated=transform_binding(original)
    p.write_bytes(out);binding.write_bytes(updated)
    receipt.write_text(json.dumps({'version':1,'source':NAME,'before':sha(raw),'after':sha(out),
        'binding':{'source':BINDING,'before':sha(original),'after':sha(updated),'complete-DT-schema-validation-claimed':False},
        'shared-resource-helper-sha256':sha((BASE/'resources.inc').read_bytes()),
        'native-userspace-startup-required':False,'board-binding-migration-required':True,
        'legacy-voltage-and-GPIO-policy-removed':True,'default-selected-in-existing-cohorts':False,
        'firmware-admitted':False,'hardware-qualified':False},indent=2)+'\n')


def transform_binding(raw,verify=True):
    lock=json.loads((BASE/'mt6990-source.lock.json').read_text())['binding']
    if verify and sha(raw)!=lock['before']:raise ValueError('MT6990 native binding differs')
    for name,value in lock['owned-snippets'].items():
        if sha((BASE/name).read_bytes())!=value:raise ValueError('MT6990 binding helper differs')
    text=raw.decode()
    for spaces in [10,12]:
        old='\n'+' '*spaces+'- mediatek,mt6779-mmc\n'
        text=once(text,old,old+' '*spaces+'- mediatek,mt6990-mmc\n')
    text=once(text,'top base register (required for MT8183).','top base register (required for MT6990 and MT8183).')
    text=once(text,'  resets:\n',(BASE/'binding-properties.inc').read_text()+
        '  power-gpio: false\n  power-gpios: false\n  only-1_8v: false\n\n  resets:\n')
    text=once(text,'allOf:\n  - $ref: mmc-controller.yaml#\n',
        'dependencies:\n  req-vcore: [dvfsrc-vcore-supply]\n  dvfsrc-vcore-supply: [req-vcore]\n\nallOf:\n  - $ref: mmc-controller.yaml#\n'+(BASE/'mt6990-binding-conditions.inc').read_text())
    result=text.encode()
    if verify and sha(result)!=lock['after']:raise ValueError('MT6990 binding postimage differs')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True)
    a=p.parse_args();prepare(a.tree,a.receipt)
