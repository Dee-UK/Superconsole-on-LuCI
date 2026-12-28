#!/usr/bin/env python3
"""Preserve pinned power providers and select Linux-owned MT6890 DVFSRC policy explicitly."""
import argparse
import hashlib
import json
from pathlib import Path

BASE=Path(__file__).resolve().parent.parent
BUCK='drivers/regulator/mt6315-regulator.c'
NAME='drivers/soc/mediatek/mtk-dvfsrc.c'


def transform(raw):
    old = '\tif (dvfsrc->dvfsrc_enable &&\n\t    of_device_is_compatible(dvfsrc->dev->of_node, "mediatek,mt6890-dvfsrc")) {'
    new = '\tif (dvfsrc->dvfsrc_enable &&\n\t    of_property_read_bool(dvfsrc->dev->of_node, "mediatek,linux-owned-policy") &&\n\t    of_device_is_compatible(dvfsrc->dev->of_node, "mediatek,mt6890-dvfsrc")) {'
    s=raw.decode()
    if s.count(old)!=1: raise ValueError('DVFSRC policy anchor changed')
    return s.replace(old,new,1).replace("e5_dvfsrc_hw_init", "mt6890_dvfsrc_hw_init").encode()


def reconcile_mt6315(raw):
    s = raw.decode()
    additions = {
        'static const struct of_device_id mt6315_of_match[] = {':
            (BASE/'recipe/mt6315-firmware.inc').read_text() + '\n',
        '\t\t.compatible = "mediatek,mt6315-regulator",':
            '\t\t.compatible = "mediatek,mt6315",\n\t}, {\n',
        '\tchip = devm_kzalloc(dev, sizeof(struct mt6315_chip), GFP_KERNEL);':
            '\tif (of_device_is_compatible(dev->of_node, "mediatek,mt6315"))\n'
            '\t\treturn mt6315_register_monitors(pdev, regmap);\n\n',
        '\tret |= regmap_write(chip->regmap, MT6315_TOP_TMA_KEY_H, PROTECTION_KEY_H);':
            '\t/* Firmware-owned monitors have no Linux shutdown sequence. */\n'
            '\tif (!chip)\n\t\treturn;\n\n',
    }
    for anchor, code in additions.items():
        if s.count(anchor) != 1:
            raise ValueError('MT6315 anchor changed: ' + anchor)
        s = s.replace(anchor, code + anchor)
    return s.encode()


def reconcile(root,lock):
    data={}
    for name,row in lock['files'].items():
        p=root/name
        if Path(name).is_absolute() or '..' in Path(name).parts or any(q.is_symlink() for q in [p,*p.parents]):
            raise ValueError('invalid power source path')
        raw=p.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=row['sha256']:
            raise ValueError('power input differs: '+name)
        data[name]=raw
    outputs = {NAME: transform(data[NAME]), BUCK: reconcile_mt6315(data[BUCK])}
    if {k: hashlib.sha256(v).hexdigest() for k, v in outputs.items()} != lock['outputs']:
        raise ValueError('power output differs')
    for name, raw in outputs.items():
        (root/name).write_bytes(raw)
    return [{'path': k, 'before': lock['files'][k]['sha256'], 'after': lock['outputs'][k]}
            for k in outputs]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True)
    a=p.parse_args()
    if a.receipt.exists(): raise ValueError('receipt already exists')
    raw=(BASE/'power-source.lock.json').read_bytes();lock=json.loads(raw)
    changes=reconcile(a.tree,lock)
    a.receipt.write_text(json.dumps({'stage':'K3-power','lock_sha256':hashlib.sha256(raw).hexdigest(),
        'recipe_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'checked_files':len(lock['files']),'changes':changes,
        'hardware_qualified':False},indent=2)+'\n')


if __name__=='__main__':main()
