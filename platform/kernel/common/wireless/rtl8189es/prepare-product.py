#!/usr/bin/env python3
"""Prepare explicit RTL production diagnostics and native regulatory authority."""
import argparse
import json
from pathlib import Path
import runpy
import shutil

BASE = Path(__file__).resolve().parent
CORE = runpy.run_path(str(BASE / 'prepare-calibration.py'))
API = CORE['API']
function = runpy.run_path(str(BASE / 'native/test_lifecycle.py'))['function']


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('product source anchor is not unique')
    return text.replace(old, new)


def outputs(source):
    result = {}
    def read(name): return API['SOURCE']['safe_file'](source, name).read_text()
    name = 'Makefile'
    text = replace_once(read(name), 'CONFIG_MP_INCLUDED = y', 'CONFIG_MP_INCLUDED = n')
    anchor = 'ccflags-y += -DRTW_SINGLE_WIPHY\n'
    result[name] = replace_once(text, anchor, anchor + 'ccflags-y += -DCONFIG_RTW_IOCTL_SET_COUNTRY\n').encode()
    result['os_dep/linux/wifi_regd.c'] = (BASE / 'product/regulatory.c').read_bytes()
    name = 'include/rtw_wifi_regd.h'
    result[name] = replace_once(read(name), 'void rtw_regd_apply_flags(struct wiphy *wiphy);',
        'void rtl8189es_sync_channel_plan(struct wiphy *wiphy);\ns16 rtl8189es_native_power_limit(struct dvobj_priv *dvobj, s16 requested);\nvoid rtw_regd_apply_flags(struct wiphy *wiphy);').encode()
    name = 'os_dep/linux/ioctl_cfg80211.c'
    text = read(name)
    old = function(text, 'rtw_cfg80211_dev_get_total_txpwr_lmt_mbm')
    text = replace_once(text, old, replace_once(old, 'return mbm;', 'return rtl8189es_native_power_limit(dvobj, mbm);'))
    old = function(text, 'cfg80211_rtw_set_txpower')
    anchor = '\tRTW_INFO(FUNC_WIPHY_FMT" type:%s(%u) mbm:%d\\n", FUNC_WIPHY_ARG(wiphy)'
    new = replace_once(old, anchor,
        '\t/* Validate before the legacy s16 conversion; never accept wrapped limits. */\n\tif (type != NL80211_TX_POWER_AUTOMATIC && (mbm < 0 || mbm >= UNSPECIFIED_MBM))\n\t\tgoto exit;\n\n' + anchor)
    result[name] = replace_once(text, old, new).encode()
    name = 'core/rtw_mlme_ext.c'
    text = read(name)
    old = function(text, 'set_chplan_hdl')
    line = '\tinit_channel_list(padapter, rfctl->channel_set, &rfctl->channel_list);\n'
    new = replace_once(old, line, '')
    anchor = '\trtw_regd_apply_flags(adapter_to_wiphy(padapter));'
    new = replace_once(new, anchor, '\trtl8189es_sync_channel_plan(adapter_to_wiphy(padapter));\n' + anchor + '\n\trtw_hal_update_txpwr_level(padapter);')
    new = replace_once(new, '\n\treturn\tH2C_SUCCESS;', '\n' + line + '\n\treturn\tH2C_SUCCESS;')
    result[name] = replace_once(text, old, new).encode()
    name = 'core/rtw_recv.c'
    text = read(name)
    result[name] = replace_once(text, 'bypass_concurrent_hdl:\n', '#ifdef CONFIG_MP_INCLUDED\nbypass_concurrent_hdl:\n#endif\n').encode()
    name = 'hal/hal_com_phycfg.c'
    text = read(name)
    old = function(text, 'phy_is_txpwr_user_mbm_valid')
    anchor = '\t/* 1T upper bound check */'
    new = replace_once(old, anchor, '\t/* Negative user targets need separate physical qualification. */\n\tif (mbm < 0)\n\t\treturn 0;\n\n' + anchor)
    result[name] = replace_once(text, old, new).encode()
    return result


def prepare(source, tree):
    if tree.exists() or tree.is_symlink():
        raise ValueError('fresh product driver workspace required')
    lock = json.loads((BASE / 'product.source.lock.json').read_text())
    before = API['inventory'](source)
    if API['SOURCE']['identity'](before) != lock['input-inventory-sha256']:
        raise ValueError('complete native-stack source differs')
    changed = outputs(source)
    if set(changed) != set(lock['files']):
        raise ValueError('product source change inventory differs')
    expected = dict(before)
    for name, raw in changed.items():
        if before[name]['sha256'] != lock['files'][name]['before'] or CORE['sha'](raw) != lock['files'][name]['after']:
            raise ValueError('product source pre/postimage differs: ' + name)
        expected[name] = {**before[name], 'sha256': CORE['sha'](raw)}
    if API['SOURCE']['identity'](expected) != lock['output-inventory-sha256']:
        raise ValueError('complete product source postimage differs')
    tree.mkdir(parents=True)
    for name, row in expected.items():
        out = API['SOURCE']['safe_file'](tree, name)
        out.parent.mkdir(parents=True, exist_ok=True)
        if name in changed: out.write_bytes(changed[name])
        else: shutil.copyfile(API['SOURCE']['safe_file'](source, name), out)
        out.chmod(0o755 if row['executable'] else 0o644)
    if API['inventory'](tree) != expected:
        raise ValueError('written product source differs')
    return {'version': 1, 'scope': 'Native policy preservation and explicit production diagnostic source preparation',
            'input-inventory-sha256': lock['input-inventory-sha256'],
            'output-inventory-sha256': lock['output-inventory-sha256'], 'files': lock['files'],
            'policy': lock['policy'], 'native-compiler-qualified': False,
            'firmware-assembly-admitted': False, 'hardware-qualified': False, 'deployment-authorised': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'tree', 'receipt'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    if args.receipt.exists(): raise ValueError('product source receipt exists')
    args.receipt.write_text(json.dumps(prepare(args.source, args.tree), indent=2) + '\n')
