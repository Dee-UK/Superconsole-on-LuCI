#!/usr/bin/env python3
"""Actual controller/observer against one stateful external modem boundary."""
import argparse,json,os,subprocess,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--library',type=Path,required=True);p.add_argument('--report',type=Path,required=True);p.add_argument('--previous-binary',type=Path);a=p.parse_args()
generation='01234567-89ab-cdef-0123-456789abcdef:123:456'
cases=[]
with tempfile.TemporaryDirectory(prefix='er701-session-')as tmp:
 root=Path(tmp)
 def run(case,op,scenario='valid',profile=None,cid=None,success=True,binary=None,user="",password=""):
  directory=root/case;directory.mkdir(exist_ok=True)
  env=dict(os.environ,ER701_EXPECT_USER=user,ER701_EXPECT_PASSWORD=password,ER701_FAKE_STATE=str(directory/'modem'),ER701_FAKE_AUDIT=str(directory/'audit'),ER701_FAKE_SCENARIO=scenario,ASAN_OPTIONS='detect_leaks=0:abort_on_error=1',UBSAN_OPTIONS='halt_on_error=1')
  cmd=[str(binary or a.binary),'--library',str(a.library),'--operation',op,'--generation',generation]
  if cid is not None:cmd+=['--cid',str(cid)]
  r=subprocess.run(cmd,input=profile,text=True,capture_output=True,env=env,timeout=70)
  assert 'Sanitizer'not in r.stderr and 'runtime error:'not in r.stderr,(case,r.stderr)
  assert r.returncode==(0 if success else 124 if scenario=='init_deadline'else 1),(case,r.returncode,r.stdout,r.stderr)
  rows=r.stdout.splitlines();report=json.loads(r.stdout);assert report['state']==('reported'if success else'unavailable'),report
  if report.get('error')!='process_deadline':assert report['generation']==generation
  if not success:assert report.get('session')is None and report.get('radio')is None
  if scenario=='last_pdn_guard'and op=='disconnect'and not success:assert 'MIPC_MODEM_RESULT code=1310891'in r.stderr
  return report
 # One modem across real processes: connect, observe, disconnect, change profile.
 cfg=run('lifecycle','data-config');assert cfg['data_before']==[0,0,1,0,0,0]
 r=run('lifecycle','connect',profile='first.example\n');assert r['session']['facts']['apn']=='first.example'and r['session']['facts']['ipv4']==['10.0.0.2']
 assert r['mobile_data_enabled_verified']and r['data_allow_acknowledged']and r['data_before']==[0,0,1,0,0,0]and r['data_after']==[1,0,1,0,0,0]
 assert r['requested_bearer_bitmask']==0xfffdffff
 assert 'bearer 4294836223 0' in (root/'lifecycle/audit').read_text()
 cases.append('SDK bearer default is encoded on the wire during the stateful activation lifecycle')
 r=run('lifecycle','query',cid=0);assert r['session']['facts']['apn']=='first.example'
 run('lifecycle','disconnect',cid=0);run('lifecycle','query',cid=0,success=False)
 assert 'local-release 0 6'in(root/'lifecycle/audit').read_text()
 cases.append('disconnect requests typed local AP release without exempting a rejected result')
 if a.previous_binary:
  run('last-pdn','connect','last_pdn_guard',profile='first.example\n',binary=a.previous_binary)
  old=run('last-pdn','disconnect','last_pdn_guard',cid=0,binary=a.previous_binary,success=False);assert old['error']=='modem_failure'
  run('last-pdn','query','last_pdn_guard',cid=0,success=False)
  run('last-pdn','connect','last_pdn_guard',profile='first.example\n')
  run('last-pdn','disconnect','last_pdn_guard',cid=0)
  assert 'local-release 0 6'in(root/'last-pdn/audit').read_text()
  cases.append('retained old controller reproduces captured last-PDN rejection; new local release reconnects and confirms in shared state')
 r=run('lifecycle','connect',profile='second.example\n');assert r['session']['facts']['apn']=='second.example'and r['session']['facts']['ipv4']==['10.0.0.3']
 run('lifecycle','disconnect',cid=0);cases.append('real controller connect/query/disconnect/profile-change; no stale facts')
 r=run('chap-empty','connect','chap_empty',profile='lab.example\nauth=chap-empty\n')
 assert r['requested_auth_type']==2 and r['activation_confirmed'] and r['session']['facts']['apn']=='lab.example'
 run('chap-empty','query','chap_empty',cid=0);run('chap-empty','disconnect','chap_empty',cid=0)
 cases.append('explicit CHAP uses exact typed auth and zero-filled credential buffers through connect/query/disconnect')
 cases.append('mobile-data enable and PS0 data permission precede activation; roaming/VoLTE/IMS preserved')
 r=run('network-apn-dual','connect','network_apn_dual',profile='lab.example\n')
 assert r['session']['facts']['apn']=='lab.example.mnc020.mcc234.gprs'and r['session']['facts']['pdp_type']==3
 assert r['profile_validation']['apn_matches']and r['profile_validation']['ipv4_compatible_pdp']
 run('network-apn-dual','query','network_apn_dual',cid=0);run('network-apn-dual','disconnect','network_apn_dual',cid=0)
 cases.append('configured NI matches only a valid network OI suffix; IPv4 facts retained on a dual-stack PDN')
 for scenario in ['invalid_operator_suffix','ipv6_only']:
  r=run(scenario,'connect',scenario,profile='lab.example\n',success=False);assert r['cleanup_confirmed']and r['error']=='session_profile_mismatch'
  cases.append(scenario+' remains unavailable and cleans only its accepted CID')
 for scenario in ['valid','diag_bad_ps','diag_unknown_reg','diag_ps_failure','diag_long_apn','diag_bad_cause']:
  d=run('diagnostic-'+scenario,'diagnostic',scenario)['diagnostic'];assert d['read']
  if scenario=='valid':assert d['registration']==1 and d['packet_attach']==1 and d['initial_apn']=='seed.example'
  if scenario in ['diag_bad_ps','diag_ps_failure']:assert d['registration']is None and d['packet_attach']is None
  if scenario=='diag_unknown_reg':assert d['registration']is None and d['packet_attach']==1
  if scenario in ['diag_long_apn','diag_bad_cause']:assert d['initial_apn']is None and d['attach_cause']is None
  cases.append(scenario+' read-only typed diagnostics')
 # The admitted read-only radio path includes initial attach; no setters or
 # credential values may escape. Missing is distinct from explicitly empty.
 for scenario,want in [('valid',False),('diag_credentials_set',True),('diag_credentials_missing',None),('diag_credentials_partial',None),('diag_credentials_oversized',None)]:
  report=run('radio-credentials-'+scenario,'radio',scenario)
  d=report['diagnostic'];assert d['initial_credentials_set']is want,(scenario,d)
  assert d['initial_apn']=='seed.example' and 'SYNTHETIC-IA-CREDENTIAL-DO-NOT-EMIT'not in json.dumps(report)
  audit=(root/('radio-credentials-'+scenario)/'audit').read_text()
  assert 'tlv 'not in audit and 'request 2561 'not in audit
  cases.append(scenario+' read-only initial-attach credential presence; no contents emitted')
 rejected=run('resource-refusal','connect','data_resource_reject',profile='lab.example\n',success=False)
 assert rejected['activation_result']==1316593 and rejected['data_allow_acknowledged']and rejected['diagnostic']['registration']==1 and rejected['session']is None
 cases.append('acknowledged data permission plus resource rejection remains unavailable with exact cause/diagnostics')
 for scenario,error in [('data_config_missing','malformed_data_config'),('data_config_bad_value','malformed_data_config'),('data_config_bad_width','malformed_data_config'),('data_config_timeout','reply_unavailable'),('data_enable_not_applied','mobile_data_not_enabled'),('data_policy_changed','unrequested_modem_policy_change'),('data_allow_failure','modem_failure')]:
  r=run(scenario,'connect',scenario,profile='lab.example\n',success=False);assert r['error']==error and not r['activation_confirmed'],r;cases.append(scenario+' refuses activation')
 for scenario,error in [('hardware_off','hardware_radio_off'),('radio_missing','malformed_radio'),('radio_bad_value','malformed_radio'),('radio_bad_width','malformed_radio'),('radio_timeout','reply_unavailable'),('radio_verify_off','radio_not_on'),('activation_failure','modem_failure'),('activation_timeout','reply_unavailable'),('missing_result','malformed_result'),('encode_failure','request_encoding'),('request_oom','request_allocation'),('init_failure','transport_init'),('init_deadline','process_deadline')]:
  r=run(scenario,'connect',scenario,profile='lab.example\n',success=False);assert r['error']==error,(scenario,r);cases.append(scenario)
 for scenario in ['query_mismatch','query_timeout','activation_bad_interface']:
  r=run(scenario,'connect',scenario,profile='lab.example\n',success=False)
  assert r['cleanup_attempted']and r['cleanup_confirmed'],r
  run(scenario,'query',cid=0,success=False);cases.append(scenario+' rolls back accepted activation')
 # A timed-out activation is not retried. A later explicit read can discover it.
 r=run('activation_timeout','query',cid=0);assert r['session']['facts']['apn']=='lab.example'
 run('activation_timeout','disconnect',cid=0);cases.append('uncertain activation queried and explicitly disconnected without duplicate activation')
 # Real controller/decoder across successive processes, including secrets that
 # would break shell/JSON interpolation. The fake only verifies the SDK edge.
 for pdp in [1,2,3]:
  for auth in [0,1,2,3]:
   case='profile-v2-%d-%d'%(pdp,auth)
   user="" if not auth else "user'\"$`\\name"
   password="" if not auth else "secret'\"$`\\value"
   profile='lab.example\nprofile-v2\n%d\n%d\n%d\n%s\n%s\n'%(pdp,3,auth,user,password)
   r=run(case,'connect',profile=profile,user=user,password=password)
   assert r['requested_pdp_type']==pdp and r['requested_roaming_type']==3 and r['requested_auth_type']==auth
   assert r['profile_validation']['pdp_compatible'] and r['session']['facts']['pdp_type']==pdp
   assert not password or password not in json.dumps(r)
   q=run(case,'query',cid=0);assert q['session']['facts']['pdp_type']==pdp
   run(case,'disconnect',cid=0);run(case,'query',cid=0,success=False)
   assert 'auth %d 0'%auth in (root/case/'audit').read_text()
   cases.append(case+' typed SDK widths, credential padding, observation and owned retirement')
 # Malformed/extra profile data is rejected before loading any vendor library.
 for profile in ['lab.example\nprofile-v2\n4\n1\n0\n\n\n','lab.example\nprofile-v2\n1\n1\n0\nsecret\n\n','lab.example\nprofile-v2\n1\n1\n1\n'+'u'*64+'\npass\n','lab.example\nprofile-v2\n1\n1\n1\nuser\npass\x00hidden\n','','\n','bad"apn\n','a'*101+'\n','valid.example\nsecond\n','no-newline','valid.example\nauth=pap\n','valid.example\nauth=chap-empty','valid.example\nauth=chap-empty\nextra\n','valid.example\nusername=secret\n']:
  cmd=[str(a.binary),'--library',str(a.library),'--operation','connect','--generation',generation]
  r=subprocess.run(cmd,input=profile,text=True,capture_output=True);assert r.returncode==2 and not r.stdout
 cases.append('bounded single profile input refuses malformed or extra fields before transport')
 r=subprocess.run([str(a.binary),'--describe'],capture_output=True,text=True,check=True);assert json.loads(r.stdout)['host_network_owner']=='OpenWrt';cases.append('describe is transport-free')
 for directory in root.iterdir():
  if(directory/'audit').exists():
   requests=[line for line in(directory/'audit').read_text().splitlines()if line.startswith('request ')]
   if directory.name in ['hardware_off','radio_missing','radio_bad_value','radio_bad_width','missing_result']:
    assert len(requests)==1,(directory.name,requests)
 result=dict(status='STATEFUL_MODEM_SESSION_CONTROLLER_INTEGRATION_PASS',count=len(cases),cases=cases,address_undefined_sanitizers=True,router_management_imported=False)
 a.report.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
