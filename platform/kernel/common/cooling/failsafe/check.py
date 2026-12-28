#!/usr/bin/env python3
"""Execute actual fault-floor/validity code with memory-only lifecycle oracles."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent


def check(sanitize=True):
    floor = (BASE/'floor.h').read_text(); sensor = (BASE/'sensor-validity.inc').read_text()
    changes = [('sensor', 'WRITE_ONCE(tz->sc_sensor_fault, !valid);', 'WRITE_ONCE(tz->sc_sensor_fault, valid);'),
               ('sensor', 'if (valid && !READ_ONCE(tz->sc_sensor_fault))', 'if (!valid || !READ_ONCE(tz->sc_sensor_fault))'),
               ('sensor', 'cdev->updated = !__thermal_cdev_update(cdev);', 'cdev->updated = (__thermal_cdev_update(cdev), true);'),
               ('sensor', 'if (!cdev->ops->sc_temperature_fail_safe)', 'if (false && !cdev->ops->sc_temperature_fail_safe)'),
               ('sensor', 'mutex_lock(&cdev->lock);', '(void)cdev;'),
               ('floor', '(!has_binding || sensor_fault)', '((false && !has_binding) || sensor_fault)'),
               ('floor', 'if (enabled &&', 'if ((true || enabled) &&')]
    variants = [('actual', floor, sensor, []), ('disabled', floor, sensor, ['-DCONFIG_SC_THERMAL_CDEV_FAILSAFE=0']),
                ('positive-errors', floor, sensor, ['-DMODEL_ERROR=37'])]
    for number, (kind, old, new) in enumerate(changes):
        original = floor if kind == 'floor' else sensor
        if original.count(old) != 1: raise ValueError('fault-floor mutation anchor differs')
        variants.append(('unsafe-'+str(number), floor.replace(old,new) if kind=='floor' else floor,
                         sensor.replace(old,new) if kind=='sensor' else sensor, []))
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory); (root/'model.c').write_bytes((BASE/'model.c').read_bytes())
        for name, f, s, flags in variants:
            (root/'floor.h').write_text(f); (root/'sensor-validity.inc').write_text(s); exe = root/name
            command = ['cc', '-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror', '-fno-omit-frame-pointer', *flags]
            if sanitize: command += ['-fsanitize=address,undefined']
            built = subprocess.run(command+[str(root/'model.c'), '-o', str(exe)], capture_output=True, text=True, timeout=30)
            if built.returncode: raise ValueError('fault-floor model compilation failed: '+built.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30)
            if not name.startswith('unsafe-'):
                if ran.returncode or ran.stdout != 'PASS 1369 native cooling fault-floor cases; ordinary memory/lock oracle only\n':
                    raise ValueError('fault-floor model failed: '+name+': '+ran.stdout+ran.stderr)
            elif ran.returncode == 0 or 'FAIL line' not in ran.stderr:
                raise ValueError('unsafe fault-floor escaped or failed for unrelated reason: '+name+': '+ran.stderr)
    return {'version':1, 'scope':'Actual optional thermal fault-floor/validity helper, ordinary-memory/lock oracle',
            'cases-per-variant':1369, 'passing-variants':['enabled-negative-errors','enabled-positive-errors','disabled'],
            'unsafe-controls-rejected':len(changes), 'sanitizers':sanitize,
            'source-sha256':{n:hashlib.sha256((BASE/n).read_bytes()).hexdigest() for n in ['floor.h','sensor-validity.inc','model.c']},
            'real-Linux-locking-or-cooling-device-qualified':False, 'temperature-curve-or-minimum-duty-qualified':False,
            'profile-or-cohort-selected':False, 'hardware-accessed':False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);p.add_argument('--no-sanitize',action='store_true');a=p.parse_args()
    if a.out.exists(): raise ValueError('preserve earlier native cooling evidence')
    a.out.write_text(json.dumps(check(not a.no_sanitize),indent=2)+'\n');print('PASS 4107 native cooling fault-floor cases /7 unsafe controls; no hardware')
