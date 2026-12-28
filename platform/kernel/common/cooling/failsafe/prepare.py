#!/usr/bin/env python3
"""Prepare an opt-in native cooling fault floor; never select a board curve."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
OWNED = {'drivers/thermal/sc-thermal-failsafe.h': 'floor.h',
         'drivers/thermal/sc-thermal-sensor.inc': 'sensor-validity.inc',
         'drivers/thermal/sc-thermal-bindings.inc': 'dt-bindings.inc'}
PATHS = ['include/linux/thermal.h', 'drivers/thermal/thermal_core.h',
         'drivers/thermal/thermal_core.c', 'drivers/thermal/thermal_helpers.c',
         'drivers/hwmon/pwm-fan.c', 'drivers/thermal/Kconfig']


def once(text, old, new):
    if text.count(old) != 1: raise ValueError('native thermal anchor differs: '+old[:70])
    return text.replace(old, new)


def transform(texts, thermal_api='6.12'):
    if set(texts) != set(PATHS): raise ValueError('complete six-file native thermal source set required')
    if thermal_api not in ['6.12', '6.18']: raise ValueError('unsupported native thermal API')
    result = dict(texts)
    n = 'include/linux/thermal.h'
    result[n] = once(texts[n], 'struct thermal_cooling_device_ops {',
                     'struct thermal_cooling_device_ops {\n\t/* Internal v1: opt in to sensor-fault maximum cooling demand. */\n\tbool sc_temperature_fail_safe;')
    result[n] = once(result[n], 'struct thermal_cooling_device {',
                     'struct thermal_cooling_device {\n\t/* Internal v2: required instances derived from standard DT maps. */\n\tunsigned int sc_required_bindings;')
    n = 'drivers/thermal/thermal_core.h'
    result[n] = once(texts[n], '\tu8 state;\n', '\tu8 state;\n\tbool sc_sensor_fault;\n')
    result[n] = once(result[n], 'void __thermal_cdev_update(struct thermal_cooling_device *cdev);',
                     'int __thermal_cdev_update(struct thermal_cooling_device *cdev);')
    if thermal_api == '6.18':
        # This native API removed instance->tz. Retain a private owner solely
        # for fault aggregation, initialized before the instance is linked.
        result[n] = once(result[n], 'struct thermal_instance {',
                         'struct thermal_instance {\n\tstruct thermal_zone_device *sc_fault_zone;')
    n = 'drivers/thermal/thermal_helpers.c'; text = texts[n]
    text = once(text, '#include "thermal_core.h"', '#include "thermal_core.h"\n#include "sc-thermal-failsafe.h"')
    text = once(text, 'void __thermal_cdev_update(struct thermal_cooling_device *cdev)',
                'int __thermal_cdev_update(struct thermal_cooling_device *cdev)')
    text = once(text, '\tunsigned long target = 0;\n', '\tunsigned long target = 0;\n\tbool sensor_fault = false;\n\tint ret;\n')
    text = once(text, '\tbool sensor_fault = false;\n', '\tbool sensor_fault = false;\n\tunsigned int bindings = 0;\n')
    owner = 'tz' if thermal_api == '6.12' else 'sc_fault_zone'
    text = once(text, 'list_for_each_entry(instance, &cdev->thermal_instances, cdev_node) {\n\t\tif (instance->target',
                'list_for_each_entry(instance, &cdev->thermal_instances, cdev_node) {\n\t\tbindings++;\n\t\tsensor_fault |= READ_ONCE(instance->'+owner+'->sc_sensor_fault);\n\t\tif (instance->target')
    text = once(text, '\tthermal_cdev_set_cur_state(cdev, target);\n', '''\ttarget = sc_thermal_fault_floor(target, cdev->max_state,
\t\tIS_ENABLED(CONFIG_SC_THERMAL_CDEV_FAILSAFE) && cdev->ops->sc_temperature_fail_safe,
\t\tsc_thermal_bindings_complete(bindings, cdev->sc_required_bindings), sensor_fault);
\tret = thermal_cdev_set_cur_state(cdev, target);
\tif (ret) {
\t\tdev_err_ratelimited(&cdev->device, "cooling state %lu failed: %d\\n", target, ret);
\t\treturn ret;
\t}
''')
    text = once(text, '\tdev_dbg(&cdev->device, "set to state %lu\\n", target);\n}',
                '\tdev_dbg(&cdev->device, "set to state %lu\\n", target);\n\treturn 0;\n}')
    text = once(text, '\t\t__thermal_cdev_update(cdev);\n\t\tcdev->updated = true;',
                '\t\tcdev->updated = !__thermal_cdev_update(cdev);')
    if thermal_api == '6.18':
        text = once(text, '\t__thermal_cdev_update(cdev);\n}',
                    '\tif (__thermal_cdev_update(cdev))\n\t\tcdev->updated = false;\n}')
    result[n] = text
    n = 'drivers/thermal/thermal_core.c'; text = texts[n]
    if thermal_api == '6.18':
        text = once(text, '\tdev->cdev = cdev;', '\tdev->cdev = cdev;\n\tdev->sc_fault_zone = tz;')
    text = once(text, '#include "thermal_hwmon.h"', '#include "thermal_hwmon.h"\n#include "sc-thermal-sensor.inc"\n#include "sc-thermal-bindings.inc"')
    text = once(text, '\tcdev->ops = ops;\n', '\tcdev->ops = ops;\n\tcdev->sc_required_bindings = IS_ENABLED(CONFIG_SC_THERMAL_CDEV_FAILSAFE) &&\n\t\tops->sc_temperature_fail_safe ? sc_thermal_required_bindings(cdev) : 0;\n')
    text = once(text, '\ttz->mode = mode;\n', '\ttz->mode = mode;\n\tif (mode == THERMAL_DEVICE_DISABLED)\n\t\tsc_thermal_sensor_validity(tz, false);\n')
    text = once(text, '\ttz->temperature = THERMAL_TEMP_INIT;\n',
                '\ttz->temperature = THERMAL_TEMP_INIT;\n\tWRITE_ONCE(tz->sc_sensor_fault, true);\n')
    text = once(text, '\tif (ret) {\n\t\tthermal_zone_recheck(tz, ret);',
                '\tif (ret) {\n\t\tsc_thermal_sensor_validity(tz, false);\n\t\tthermal_zone_recheck(tz, ret);')
    text = once(text, '\t} else if (temp <= THERMAL_TEMP_INVALID) {',
                '\t} else if (temp <= THERMAL_TEMP_INVALID) {\n\t\tsc_thermal_sensor_validity(tz, false);')
    text = once(text, '\tif (governor->manage)\n\t\tgovernor->manage(tz);',
                '\tif (governor->manage)\n\t\tgovernor->manage(tz);\n\t/* Release fault demand only after a real sample and normal management. */\n\tsc_thermal_sensor_validity(tz, true);')
    for reason in ['BIND', 'UNBIND']:
        if thermal_api == '6.12':
            # This API already holds cdev->lock around both callbacks.
            indent = '\t\t'+ ('\t' if reason == 'UNBIND' else '')
            old = indent+'thermal_governor_update_tz(tz, THERMAL_TZ_'+reason+'_CDEV);'
            new = old+'\n'+indent+'if (cdev->ops->sc_temperature_fail_safe)\n'+indent+'\tcdev->updated = !__thermal_cdev_update(cdev);'
        else:
            # 6.18 moved instance insertion/removal into scoped-lock helpers;
            # governor notification runs after that cdev lock has been released.
            old = '\tthermal_governor_update_tz(tz, THERMAL_TZ_'+reason+'_CDEV);'
            new = old+'''\n\tif (cdev->ops->sc_temperature_fail_safe) {
\t\tmutex_lock(&cdev->lock);
\t\tcdev->updated = !__thermal_cdev_update(cdev);
\t\tmutex_unlock(&cdev->lock);
\t}'''
        text = once(text, old, new)
    old = '\ttz->state |= TZ_STATE_FLAG_SUSPENDED;\n\n\t/* Prevent new work from getting to the workqueue subsequently. */'
    text = once(text, old, '\tsc_thermal_sensor_validity(tz, false);\n'+old)
    result[n] = text
    n = 'drivers/hwmon/pwm-fan.c'; text = texts[n]
    # Suspend powers PWM off without changing its cached cooling state. Resume
    # must not treat that cache as proof that the actuator is still enabled.
    text = once(text, '\tif (state == ctx->pwm_fan_state)\n',
                '\tif (state == ctx->pwm_fan_state && ctx->enabled)\n')
    text = once(text, 'static const struct thermal_cooling_device_ops pwm_fan_cooling_ops = {',
                'static const struct thermal_cooling_device_ops pwm_fan_cooling_ops = {\n\t.sc_temperature_fail_safe = IS_ENABLED(CONFIG_SC_THERMAL_CDEV_FAILSAFE),')
    text = once(text, '\treturn set_pwm(ctx, ctx->pwm_value);\n',
                '\tif (IS_ENABLED(CONFIG_SC_THERMAL_CDEV_FAILSAFE) && ctx->cdev)\n\t\treturn pwm_fan_set_cur_state(ctx->cdev, ctx->pwm_fan_max_state);\n\treturn set_pwm(ctx, ctx->pwm_value);\n')
    result[n] = text
    n = 'drivers/thermal/Kconfig'
    if 'SC_THERMAL_CDEV_FAILSAFE' in texts[n]: raise ValueError('thermal feature already prepared')
    result[n] = texts[n]+'''\nconfig SC_THERMAL_CDEV_FAILSAFE
\tbool "Maximum demand for opted-in cooling on invalid sensor data"
\tdepends on THERMAL
\tdefault n
\thelp
\t  Preserve normal Linux thermal governors, adding a maximum-state floor
\t  for opted-in PWM fans while any bound sensor is invalid or no zone is
\t  bound. Keeps errors visible and restores maximum on fan resume.
\t  This optional source feature selects no board curve or temperature.
'''
    return result


def prepare(root, lock):
    if (lock.get('version') != 1 or set(lock['files']) != set(PATHS) or
            set(lock['owned']) != set(OWNED)): raise ValueError('unsupported thermal source seal')
    texts = {}
    for n, pins in lock['files'].items():
        p = root/n
        if p.is_symlink() or any(q.is_symlink() for q in p.parents) or not p.is_file():
            raise ValueError('ordinary native thermal input required')
        raw = p.read_bytes()
        if sha(raw) != pins['before']: raise ValueError('native thermal preimage differs: '+n)
        texts[n] = raw.decode()
    result = transform(texts, lock.get('thermal-core-api', '6.12'))
    if set(result) != set(lock['files']): raise ValueError('complete native thermal source set required')
    for n, text in result.items():
        if sha(text.encode()) != lock['files'][n]['after']: raise ValueError('native thermal postimage differs: '+n)
    pending = {}
    for n, source in OWNED.items():
        p = root/n;raw = (BASE/source).read_bytes()
        if p.exists() or p.is_symlink() or any(q.is_symlink() for q in p.parents) or sha(raw) != lock['owned'][n]:
            raise ValueError('owned thermal include conflict')
        pending[p] = raw
    for n, text in result.items(): (root/n).write_text(text)
    for p, raw in pending.items(): p.write_bytes(raw)
    return {'version': 1, 'internal-source-interface-version': 2, 'thermal-core-api': lock.get('thermal-core-api', '6.12'), 'source-changes': lock['files'],
            'owned-includes': lock['owned'], 'feature': 'SC_THERMAL_CDEV_FAILSAFE',
            'default-selection': 'n', 'normal-governors-retained': True,
            'board-curve-or-DT-changed': False, 'cohort-selected': False, 'hardware-qualified': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree', type=Path, required=True);p.add_argument('--out', type=Path, required=True)
    p.add_argument('--source-lock',type=Path,default=BASE/'source.lock.json')
    a = p.parse_args()
    if a.out.exists(): raise ValueError('preserve earlier thermal source evidence')
    a.out.write_text(json.dumps(prepare(a.tree.resolve(), json.loads(a.source_lock.read_text())),indent=2)+'\n')
