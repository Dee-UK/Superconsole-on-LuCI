#!/usr/bin/env python3
"""Exercise exact sealed native PWM resume/state callbacks, including cold MAX."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
BASE=Path(__file__).resolve().parent
FUNCTION=runpy.run_path(str(BASE.parents[1]/'power/consumer/prepare.py'))['function']

def check(reference,lock,sanitize=True):
    raw=reference.read_bytes();sha=lambda b:hashlib.sha256(b).hexdigest()
    if sha(raw)!=lock['files']['drivers/hwmon/pwm-fan.c']['after']:raise ValueError('sealed actual PWM driver required')
    text=raw.decode().replace('static int\npwm_fan_set_cur_state(', 'static int pwm_fan_set_cur_state(')
    body='\n'.join(FUNCTION(text,name) for name in ['pwm_fan_set_cur_state','pwm_fan_resume'])
    old='if (state == ctx->pwm_fan_state && ctx->enabled)';assert body.count(old)==1
    variants=[('enabled',body,1),('disabled',body,0),('unsafe-cache-only',body.replace(old,'if (state == ctx->pwm_fan_state)'),1)]
    counts={}
    with tempfile.TemporaryDirectory() as temporary:
        root=Path(temporary)
        for name,source,selected in variants:
            c=root/(name+'.c');exe=root/name;c.write_text((BASE/'resume-model.c').read_text().replace('/* NATIVE */',source))
            cmd=['cc','-std=c11','-O1','-Wall','-Wextra','-Werror','-DCONFIG_SC_THERMAL_CDEV_FAILSAFE='+str(selected)]
            if sanitize:cmd+=['-fsanitize=address,undefined']
            subprocess.run(cmd+[str(c),'-o',str(exe)],check=True,capture_output=True,timeout=30)
            ran=subprocess.run([str(exe)],capture_output=True,text=True,timeout=30)
            if name.startswith('unsafe'):
                if not ran.returncode or 'FAIL ' not in ran.stderr:raise ValueError('old cached-MAX resume bug escaped')
            else:
                match=re.fullmatch(r'PASS PWM_RESUME (\d+) cases; actual native callbacks with PWM/PM boundaries modeled\n',ran.stdout)
                if ran.returncode or not match:raise ValueError('native resume model failed: '+ran.stderr)
                counts[name]=int(match[1])
    return {'version':1,'actual-native-callback-cases':counts,'old-resume-bug-reproduced-and-rejected':True,
        'pwm-driver-sha256':sha(raw),'sanitizers':sanitize,'hardware-qualified':False,
        'scope':'Actual sealed native resume/set-state bodies; physical power, PWM application and PM ordering modeled'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',type=Path,required=True);p.add_argument('--source-lock',type=Path,default=BASE/'source.lock.json');p.add_argument('--out',type=Path,required=True);p.add_argument('--no-sanitize',action='store_true');a=p.parse_args()
    if a.out.exists():raise ValueError('preserve prior resume evidence')
    a.out.write_text(json.dumps(check(a.reference,json.loads(a.source_lock.read_text()),not a.no_sanitize),indent=2)+'\n');print('PASS actual PWM resume and cache-only unsafe control; no hardware')
