#!/usr/bin/env python3
"""Refuse effective Kconfig changes outside an explicit policy and derived settings."""
import argparse
import hashlib
import json
from pathlib import Path
import re


def settings(raw):
    result={}
    for line in raw.decode().splitlines():
        assigned=re.fullmatch(r'(CONFIG_\w+)=(.+)',line)
        disabled=re.fullmatch(r'# (CONFIG_\w+) is not set',line)
        if assigned:key,value=assigned.groups()
        elif disabled:key,value=disabled[1],'n'
        else:continue
        if key in result:raise ValueError('duplicate Kconfig setting: '+key)
        result[key]=value
    return result


def verify(before,after,policy,derived):
    for values in (policy,derived):
        if not isinstance(values,dict) or any(not isinstance(k,str) or not re.fullmatch(r'CONFIG_\w+',k) or not isinstance(v,str) for k,v in values.items()):raise ValueError('invalid configuration policy')
    if set(policy)&set(derived):raise ValueError('policy and derived settings overlap')
    for key,value in policy.items():
        if after.get(key,'n')!=value:raise ValueError('requested Kconfig selection not met: '+key)
    allowed={**policy,**derived}
    changes={}
    for key in sorted(before.keys()|after.keys()):
        old,new=before.get(key,'n'),after.get(key,'n')
        if old==new:continue
        if key not in allowed or new!=allowed[key]:raise ValueError('undeclared Kconfig change: '+key+' '+old+' -> '+new)
        changes[key]={'before':old,'after':new,'kind':'explicit' if key in policy else 'derived'}
    return changes


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('before','after','policy','derived','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('output exists')
    paths=[a.before,a.after,a.policy,a.derived];raw=[v.read_bytes() for v in paths]
    changes=verify(settings(raw[0]),settings(raw[1]),settings(raw[2]),json.loads(raw[3]))
    a.output.write_text(json.dumps({'scope':'effective Kconfig transition only, not hardware qualification','inputs':{role:{'basename':p.name,'sha256':hashlib.sha256(b).hexdigest()} for role,p,b in zip(('before','after','policy','derived'),paths,raw)},'changes':changes},indent=2)+'\n')
