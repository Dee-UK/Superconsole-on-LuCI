#!/usr/bin/env python3
"""Create a shareable capability snapshot without unit identity, MAC or calibration values."""
import argparse
import hashlib
import json
from pathlib import Path

def summarize(raw):
    lines=raw.decode().splitlines()
    if not lines or lines[0]!='SC_KERNEL_HARDWARE_INVENTORY\t1' or lines[-1]!='SC_KERNEL_HARDWARE_INVENTORY_END\t1':raise ValueError('incomplete inventory')
    rows=[]
    for line in lines[1:-1]:
        row=line.split('\t',2)
        if len(row)!=3:raise ValueError('invalid inventory record')
        rows.append(row)
    # Only these properties may be copied; all identity/address values are excluded.
    safe={
      'led':{'max_brightness','trigger'},'display':{'name','type','max_brightness'},
      'input':{'name','phys'},'gpio':{'base','ngpio','label'},'pwm':{'npwm'},
      'hwmon':{'name'},'thermal':{'type'},'cooling':{'type','max_state'},
      'watchdog':{'identity','state','nowayout','timeout'},'usb-gadget':{'state','maximum_speed'},
      'regulator':{'name','type','state'},'spi':{'modalias'},'usb':{'idVendor','idProduct','speed','bDeviceClass'},
      'rtc':{'name','hctosys'},'entropy':{'rng_available','rng_current'}}
    native={}
    for category,path,value in rows:
        if path.rsplit('/',1)[-1] in safe.get(category,set()):native.setdefault(category,[]).append({'path':path,'value':value})
    net={}
    for category,path,value in rows:
        if category=='mac-private' and path.rsplit('/',1)[-1] in ('addr_assign_type','addr_len'):
            net.setdefault(path.split('/')[-2],{})[path.rsplit('/',1)[-1]]=value
    drivers=sorted({value.rsplit('/',1)[-1] for c,path,value in rows if c=='platform-driver'})
    temperatures=[{'path':path,'available':value!='<unavailable>'} for c,path,value in rows if c in ('thermal','hwmon') and (path.endswith('/temp') or path.endswith('_input'))]
    return {'schema':1,'capture-sha256':hashlib.sha256(raw).hexdigest(),
      'observation':'read-only snapshot of the existing running kernel; not qualification of a newly compiled cohort',
      'kernel-release':next((v for c,p,v in rows if c=='kernel' and p=='release'),None),
      'native-interfaces':native,'temperature-readability':temperatures,'platform-drivers':drivers,'network-assignment':net,
      'nvmem-metadata-paths':sum(c=='nvmem' for c,p,v in rows),'nvmem-contents-read':False,
      'numeric-display-instance-observed':any(c=='display' for c,p,v in rows),
      'unit-identity-values-included':False,'hardware-controls-exercised':False}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    if a.output.exists():raise ValueError('output exists')
    a.output.write_text(json.dumps(summarize(a.capture.read_bytes()),indent=2)+'\n')
