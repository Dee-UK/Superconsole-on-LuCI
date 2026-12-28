#!/usr/bin/env python3
"""Execute the actual reconciled PHY callbacks on Y5's stateful MDIO fixture."""
import argparse,ast,hashlib,json,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;REPO=HERE.parents[1]
sys.path.insert(0,str(HERE))
from source_tools import function

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--tree',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--broadcast-before-tree',type=Path,help='execute the actual preceding startup to reproduce the shared-bus isolation gap')
a=p.parse_args();a.output.mkdir(mode=0o700,parents=True,exist_ok=False)
harness=HERE/'rtl8221-boundary.c.in'
template=harness.read_text()
template=template.replace('y5_rtl8221','e5_rtl8221').replace('superconsole,y5-210mu-eth','mediatek,mt6890-eth')
template=template.replace('#define MDIO_CTRL1_RESET 0x8000','#define MDIO_CTRL1_RESET 0x8000\n#define MDIO_CTRL1_LPOWER 0x800\ntypedef int phy_interface_t;\nenum {PHY_INTERFACE_MODE_SGMII,PHY_INTERFACE_MODE_2500BASEX};')
template=template.replace('struct phy_device{uint32_t phy_id;','struct phy_device{bool is_c45; struct{uint32_t device_ids[32];}c45_ids;int interface;uint32_t phy_id;')
template=template.replace('.phy_id=0x001cc849,','.is_c45=true,.c45_ids={.device_ids={[1]=0x001cc849}},.interface=PHY_INTERFACE_MODE_2500BASEX,.phy_id=0x001cc849,')
marker='static void msleep(unsigned n)'
pos=template.index(marker)
template=template[:pos]+'static int phy_clear_bits_mmd(struct phy_device*p,int d,int r,int mask){return phy_modify_mmd(p,d,r,mask,0);}\n'+template[pos:]
marker='static int reports,report_errors;'
pos=template.index(marker)
template=template[:pos]+'''static int genphy_c45_pma_resume(struct phy_device*p){return genphy_resume(p);}
static int rtl822xb_c45_read_status(struct phy_device*p){int ret=rtl822x_read_status(p);p->interface=PHY_INTERFACE_MODE_SGMII;return ret;}
'''+template[pos:]
folder=a.tree/'drivers/net/phy/realtek'
def noincludes(path):return '\n'.join(l for l in path.read_text().splitlines()if not l.startswith('#include'))
actual='int e5_rtl8221_match(struct phy_device*);\n'
actual+=noincludes(folder/'e5-rtl8221-serdes.c')+'\n'+noincludes(folder/'e5-rtl8221-startup.c')
actual+='\n'+function((folder/'realtek_main.c').read_text(),'e5_rtl8221_read_status')
if a.broadcast_before_tree:
 old_startup=(a.broadcast_before_tree/'drivers/net/phy/realtek/e5-rtl8221-startup.c').read_text()
 actual+='\n'+function(old_startup,'e5_rtl8221_config_init').replace('int e5_rtl8221_config_init(', 'int prior_e5_rtl8221_config_init(',1)
body=r'''
static void initialize(void){
 seed(1,3,0xc849);seed(1,0,0x2840);seed(7,0,0x1000);seed(7,16,0x121);seed(31,0xa400,0x123);
 seed(30,0x758d,2);seed(30,0x758b,1);seed(30,0x7580,22);
 selector=0x817d;seed(31,0xa438,0xa5a5);selector=0x8011;seed(31,0xa438,0xf5a5);selector=0;
}
int main(int argc,char**argv){
 CHECK(argc==3);int mode=atoi(argv[1]),arg=atoi(argv[2]);initialize();
 if(mode==0){CHECK(e5_rtl8221_probe(&phy)==0&&phy.irq==PHY_POLL&&writes==0);CHECK(e5_rtl8221_soft_reset(&phy)==0&&get(1,0)==0x2840);CHECK(e5_rtl8221_config_init(&phy)==0&&get(1,0)==0x2040);policy_correct();CHECK(e5_rtl8221_read_status(&phy)==0&&phy.link&&phy.interface==PHY_INTERFACE_MODE_2500BASEX);}
 else if(mode==14){CHECK(e5_rtl8221_config_init(&phy)==0);}
 else if(mode==1){fail_at=arg;phy.link=1;CHECK(e5_rtl8221_config_init(&phy)==-EIO&&!phy.link);fail_at=0;CHECK(e5_rtl8221_config_init(&phy)==0);policy_correct();}
 else if(mode==2){seed(1,3,0xc848);CHECK(e5_rtl8221_probe(&phy)==-ENODEV&&writes==0);}
 else if(mode==3){ready_never=1;CHECK(e5_rtl8221_probe(&phy)==-ETIMEDOUT&&writes==0&&sleeps1==1000);}
 else if(mode==4){reset_never=1;CHECK(e5_rtl8221_soft_reset(&phy)==-ETIMEDOUT&&sleeps1==500&&writes==1);}
 else if(mode==5){seed(1,0,0x8000);CHECK(e5_rtl8221_soft_reset(&phy)==-EBUSY&&writes==0);}
 else if(mode==6){handshake_never=1;CHECK(e5_rtl8221_config_init(&phy)==-ETIMEDOUT&&!phy.link&&sleeps100==100&&!(get(31,0xa400)&0x4000));}
 else if(mode==7){resume_error=-EIO;phy.link=1;CHECK(e5_rtl8221_resume(&phy)==-EIO&&!phy.link&&ops==0);}
 else if(mode==8){CHECK(e5_rtl8221_config_init(&phy)==0&&e5_rtl8221_resume(&phy)==0);policy_correct();}
 else if(mode==9){int speeds[]={10,100,1000,2500};copper_speed=speeds[arg];CHECK(e5_rtl8221_read_status(&phy)==0&&phy.link&&phy.speed==copper_speed&&phy.interface==PHY_INTERFACE_MODE_2500BASEX&&writes==0);}
 else if(mode==10){if(arg==0)copper=0;else if(arg==1)seed(30,0x758d,0);else if(arg==2)seed(30,0x758b,0);else seed(30,0x7580,2);CHECK(e5_rtl8221_read_status(&phy)==0&&!phy.link&&writes==0);}
 else if(mode==11){fail_at=arg;CHECK(e5_rtl8221_read_status(&phy)==-EIO&&!phy.link&&writes==0);}
 else if(mode==12){if(arg==0)phy.is_c45=false;else if(arg==1)phy.mdio.addr=2;else if(arg==2)phy.c45_ids.device_ids[1]=0x001cc848;else macnode.profile=0;CHECK(e5_rtl8221_probe(&phy)==-ENODEV&&ops==0&&writes==0);}
 else CHECK(0);
 refs_balanced();printf("{\"operations\":%d,\"writes\":%d}\n",ops,writes);return 0;
}
'''
if a.broadcast_before_tree:
 body=body.replace(' else CHECK(0);',r'''
 else if(mode==15){
  seed(31,0xa430,0x219a);
  CHECK(prior_e5_rtl8221_config_init(&phy)==0);
  /* External MDIO boundary: a write for address0 also reaches address1
   * while the RTL822x broadcast-listen bit remains enabled.
   */
  if(get(31,0xa430)&0x2000)seed(30,0x758d,0xdead);
  CHECK(e5_rtl8221_read_status(&phy)==0&&!phy.link);
  initialize();seed(31,0xa430,0x219a);
  CHECK(e5_rtl8221_config_init(&phy)==0&&get(31,0xa430)==0x019a);
  if(get(31,0xa430)&0x2000)seed(30,0x758d,0xdead);
  CHECK(e5_rtl8221_read_status(&phy)==0&&phy.link);
 }
 else CHECK(0);''')
source=a.output/'callbacks.private.c';source.write_text(template.replace('/* ACTUAL_CALLBACKS */',actual)+body)
exe=a.output/'callbacks.private'
q=subprocess.run(['cc','-std=gnu11','-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer','-Werror=implicit-function-declaration',str(source),'-o',str(exe)],capture_output=True,text=True)
(a.output/'compiler.log').write_text(q.stdout+q.stderr);assert q.returncode==0,q.stderr
cases=[('complete-reset-init-fixed-host',0,0),('wrong-revision',2,0),('ready-timeout',3,0),('reset-timeout',4,0),('reset-busy',5,0),('SerDes-timeout',6,0),('resume-error',7,0),('resume-reinit',8,0)]
# Count configuration I/O on its own invocation, so every operation can fail.
q=subprocess.run([str(exe),'14','0'],capture_output=True,text=True);assert q.returncode==0,q.stderr;count=json.loads(q.stdout)['operations']
cases += [('configuration-I/O-error-'+str(i),1,i)for i in range(1,count+1)]
cases += [('copper-speed-'+str(i),9,i)for i in range(4)]
cases += [('copper-or-SerDes-down-'+str(i),10,i)for i in range(4)]
cases += [('status-I/O-error-'+str(i),11,i)for i in range(1,4)]
cases += [('wrong-binding-'+str(i),12,i)for i in range(4)]
if a.broadcast_before_tree:cases += [('prior-broadcast-collision-and-native-isolation',15,0)]
results=[]
for name,mode,arg in cases:
 q=subprocess.run([str(exe),str(mode),str(arg)],capture_output=True,text=True,timeout=5)
 if q.returncode:raise RuntimeError(name+': '+q.stdout+q.stderr)
 results.append({'name':name,'passed':True})
report={'scope':'actual E5-adapted Y5 PHY callbacks on shared stateful MDIO/OF boundaries','cases':results,'configuration_I_O_points':count,'ASan_UBSan':True,'baseline_PMA_powerdown_gap_reproduced_in_model':False,'source_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in folder.glob('*')if p.is_file()},'fixture_source_sha256':hashlib.sha256(harness.read_bytes()).hexdigest(),'hardware_qualified':False,'physical_root_cause_proven':False}
report['prior_broadcast_collision_and_corrected_isolation_executed']=bool(a.broadcast_before_tree)
(a.output/'CHECK.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'cases':len(results),'configuration_I_O_points':count,'passed':True}))
