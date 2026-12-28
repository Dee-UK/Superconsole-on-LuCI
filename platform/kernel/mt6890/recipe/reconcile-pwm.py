#!/usr/bin/env python3
"""Wire the MT6890 seven-channel v1 PWM provider into the maintained native driver."""
import argparse
import hashlib
import json
from pathlib import Path
NAME='drivers/pwm/pwm-mediatek.c'
BEFORE='8b70f188942ac7a289dc09d67690232fe1be9e2a510d042f7bd8eaf370bbf9b3'

def transform(raw):
    anchor=b'static const struct pwm_mediatek_of_data mt2712_pwm_data = {'
    data=b'''static const struct pwm_mediatek_of_data mt6890_pwm_data = {
	.num_pwms = 7,
	.pwm45_fixup = false,
	.has_ck_26m_sel = false,
	.reg_offset = mtk_pwm_reg_offset_v1,
};

'''
    match=b'static const struct of_device_id pwm_mediatek_of_match[] = {\n'
    for old,new in [(anchor,data+anchor),(match,match+b'\t{ .compatible = "mediatek,mt6890-pwm", .data = &mt6890_pwm_data },\n\t{ .compatible = "mediatek,mt68xx-pwm", .data = &mt6890_pwm_data },\n'),(b'\tif (!cnt_period)\n\t\treturn -EINVAL;',b'\tif (!cnt_period) {\n\t\tret = -EINVAL;\n\t\tgoto out;\n\t}')]:
        if raw.count(old)!=1:raise ValueError('PWM anchor differs')
        raw=raw.replace(old,new)
    return raw

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--tree',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
    q=a.tree/NAME
    if a.receipt.exists() or any(x.is_symlink() for x in [q,*q.parents]):raise ValueError('existing receipt or symlink')
    raw=q.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=BEFORE:raise ValueError('PWM preimage differs')
    new=transform(raw);q.write_bytes(new)
    a.receipt.write_text(json.dumps({'path':NAME,'before':BEFORE,'after':hashlib.sha256(new).hexdigest(),'scope':'MT6890 seven-channel v1 provider and balanced clocks on zero-count rejection; no board fan enable'},indent=2)+'\n')
