#!/usr/bin/env python3
"""Execute the real loader/observer/decoder/serializer with an external MIPC fake.
No device or network server is used. External transport alone is simulated.
"""
import argparse,json,os,subprocess,time
from pathlib import Path

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--binary',type=Path,required=True);p.add_argument('--library',type=Path,required=True)
 p.add_argument('--missing-library',type=Path,required=True);p.add_argument('--report',type=Path,required=True)
 a=p.parse_args();results=[]
 def run(scenario='valid',extra=None,library=None,timeout=5):
  env=os.environ.copy();env['ER701_FAKE_SCENARIO']=scenario
  command=[str(a.binary.resolve()),'--library',str((library or a.library).resolve()),'--cid','0','--timeout-ms','100']+(extra or [])
  r=subprocess.run(command,env=env,text=True,capture_output=True,timeout=timeout)
  if any(mark in r.stderr for mark in ['ERROR: AddressSanitizer','runtime error:','UndefinedBehaviorSanitizer','LeakSanitizer']):raise AssertionError('sanitizer finding: '+scenario)
  lines=[json.loads(line) for line in r.stdout.splitlines()]
  return r,lines
 def require(ok,label):
  if not ok:raise AssertionError(label)
 def check_error(scenario,error):
  r,lines=run(scenario)
  require(r.returncode==1 and len(lines)==1 and lines[0]['error']==error and lines[0]['facts'] is None,scenario)
  results.append(scenario)
 r,lines=run()
 require(r.returncode==0 and len(lines)==1 and lines[0]['state']=='reported','basic observation')
 f=lines[0]['facts'];require(f['ipv4']==['192.0.2.10'] and f['ipv6']==['2001:db8::10'] and f['dns4']==['192.0.2.53'],'address decode')
 require(f['ifname'] is None and f['prefix4'] is None and f['prefix6'] is None,'fabricated host facts')
 require(lines[0]['host_network_owner']=='openwrt' and lines[0]['hardware_qualified'] is False,'ownership/qualification')
 require('vendor diagnostic chatter' in r.stderr and 'AUDIT requests=1 allocated=2 freed=2' in r.stderr,'library chatter or memory lifecycle')
 results.append('valid typed session; library chatter isolated')
 for scenario,expected in [('apn_padded','lab.example'),('apn_unterminated','lab.example'),('apn_empty','')]:
  r,lines=run(scenario);require(r.returncode==0 and lines[0]['facts'].get('apn')==expected,scenario+' bounded effective APN')
  require('ignored-padding'not in r.stdout,scenario+' trailing bytes exposed');results.append(scenario+' effective bounded APN')
 for scenario in ['apn_overlong','apn_unsafe']:check_error(scenario,'malformed_reply')
 r,lines=run('recover',['--samples','3'])
 require(r.returncode==1 and [x['state'] for x in lines]==['reported','unavailable','reported'],'stateful timeout recovery')
 require(lines[1]['facts'] is None and lines[2]['facts']['ipv4']==['198.51.100.20'] and lines[2]['facts']['interface_id']==4,'stale facts survived timeout/recovery')
 require('setters=0' in r.stderr and 'allocated=5 freed=5' in r.stderr,'query-only lifecycle')
 require(lines[0]['facts']['apn']=='old.example'and lines[2]['facts']['apn']=='new.example','stale APN after profile change')
 results.append('same-process session→timeout→changed session; no stale facts or setters')
 r,lines=run('apn_absent_after_recover',['--samples','3'])
 require(r.returncode==1 and lines[0]['facts']['apn']=='old.example'and lines[1]['facts']is None and lines[2]['facts']['apn']is None,'absent APN retained old profile')
 results.append('same-process APN→timeout→unknown APN; no stale profile identity')
 for scenario in ['empty','optional_absent','zero_mtu']:
  r,lines=run(scenario);require(r.returncode==0 and lines[0]['facts'] is not None,scenario)
  f=lines[0]['facts']
  if scenario=='empty':require(f['ipv4']==[] and f['ipv6']==[],'fabricated empty-session addresses')
  else:require(f['mtu4'] is None and f['mtu6'] is None,'unspecified MTU became a value')
  if scenario=='optional_absent':require(f['gateway4'] is None and f['gateway6'] is None,'fabricated gateway')
  results.append(scenario)
 for scenario,active,absent in [('retail_ipv4','ipv4','ipv6'),('retail_ipv6','ipv6','ipv4')]:
  r,lines=run(scenario);require(r.returncode==0 and lines[0]['facts'][active] and lines[0]['facts'][absent]==[],scenario+' sparse family')
  results.append(scenario+' actual retail absent inactive-family TLVs')
 r,lines=run('retail_recover',['--samples','3','--trace-widths'])
 require(r.returncode==1 and [x['state']for x in lines]==['reported','unavailable','reported'],'retail family change timeout')
 require(lines[0]['facts']['ipv6']==[] and lines[1]['facts'] is None and lines[2]['facts']['ipv4']==[] and lines[2]['facts']['ipv6'],'retail stale opposite-family facts')
 require('MIPC_REPLY_TLV type='in r.stderr and 'MIPC_REPLY_TLV'not in r.stdout,'width trace output isolation')
 results.append('stateful retail IPv4→timeout→IPv6; tracing lengths only on stderr')
 for scenario in ['orphan_v6','retail_dns_orphan']:check_error(scenario,'malformed_reply')
 for scenario in ['missing_result','short_result','missing_cid','wrong_cid','short_interface','missing_count','count_overflow','short_address','long_address','missing_address','short_dns','short_gateway','bad_mtu4','bad_mtu6','partial_malformed']:
  check_error(scenario,'malformed_reply')
 for scenario,error in [('reply_timeout','reply_unavailable'),('modem_failure','modem_failure'),('request_oom','request_allocation'),('encode_failure','request_encoding'),('init_failure','transport_init')]:check_error(scenario,error)
 r,lines=run(library=a.missing_library);require(r.returncode==1 and lines[0]['error']=='library_api','missing API admission');results.append('missing dynamic API')
 r,lines=run(library=Path('/nonexistent/er701-observer-test.so'));require(r.returncode==1 and lines[0]['error']=='library_load','bad library admission');results.append('missing library')
 for scenario in ['init_hang','reply_hang','close_hang']:
  start=time.monotonic();r,lines=run(scenario,timeout=4)
  require(r.returncode==124 and lines[-1]['error']=='process_deadline' and lines[-1]['facts'] is None and time.monotonic()-start<3.5,scenario)
  results.append(scenario+' bounded; final state invalidated')
 for args in [['--cid','8'],['--cid','-1'],['--cid','0;reboot'],['--samples','0'],['--timeout-ms','999999999999999999999999'],['--activate','yes']]:
  r,lines=run(extra=args);require(r.returncode==2 and lines==[] and 'vendor diagnostic' not in r.stderr,'bad args reached library');results.append('argument refusal '+args[0]+':'+args[1])
 r=subprocess.run([str(a.binary.resolve()),'--describe'],capture_output=True,text=True,check=True);desc=json.loads(r.stdout)
 require(desc['writes_enabled'] is False and desc['hardware_qualified'] is False,'describe claims');results.append('describe without library/device')
 report={'status':'OFFLINE_HOST_INTEGRATION_PASS_NOT_HARDWARE_ACCEPTANCE','cases':results,'count':len(results),'device_access':False}
 a.report.parent.mkdir(parents=True,exist_ok=True);a.report.write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps({'cases':len(results),'status':report['status']}))
if __name__=='__main__':main()
