const assert=require('assert');
const {runtime,settle}=require('./ui_test.cjs');
const env=(v)=>({ok:true,version:3,provider:'simulator',value:v});
function sample(time,bytes='9007199254740993') {return {schema:1,scope:'performance',boot_id:'boot-a',started_at:time,observed_at:time,configuration:'cells-a',configuration_stable:true,unavailable:[],reports:{lte_rate:{dl_mbps:1,ul_mbps:2,retained_dl_peak_mbps:9,retained_ul_peak_mbps:4},nr_rate:{dl_mbps:3,ul_mbps:4,retained_dl_peak_mbps:8,retained_ul_peak_mbps:6},rlc:{lte_dl:bytes,lte_ul:'0',nr_dl:'10',nr_ul:'0'},grants:[{role:'LTE SCC 2',ul_grants:'294',dl_grants:'3'}]}};}
(async()=>{
 const rt=runtime({'superconsole.radio.get_exploration':env(sample(100)),'superconsole.radio.get_status':{ok:false}}),m=rt.load('superconsole.exploration');
 let state=m.observe(env(sample(100)),null);assert.equal(state.delta,null);
 state=m.observe(env(sample(130,'9007199254741003')),null);assert.equal(state.delta.lte_dl,'10');
 state=m.observe(env(sample(160,'1')),null);assert.equal(state.delta,null,'counter reset must discard interval');
 let changed=sample(190);changed.configuration='cells-b';state=m.observe(env(changed),null);assert.equal(state.delta,null,'configuration change');
 changed=sample(220);changed.boot_id='boot-b';state=m.observe(env(changed),null);assert.equal(state.delta,null,'boot change');
 assert.equal(m.bytes('52040000000'),'52.04 GB');assert.equal(m.bytes('0'),'0 B');
 assert.equal(m.success('323','1'),'99.69%');assert.equal(m.success('0','0'),null);assert.equal(m.success('1','2'),null);
 assert.equal(m.delta('18446744073709551615','18446744073709551614'),'1');assert.equal(m.delta('0','1'),null);

 // Common historical and recent interpretations share thresholds but retain distinct evidence.
 const model=rt.load('superconsole.model');
 function healthSample(time,attempts='100',failures='0',losses='0') {
  const reports={};for(const group of ['lte_rach','nr_rach','lte_handover','nr_handover'])reports[group]={attempts,failures};
  for(const group of ['lte_rrc','nr_rrc'])reports[group]={requests:attempts,failures,radio_link_failures:losses};
  reports.scg={changes:attempts,failed_changes:failures,failures:losses};
  return {...sample(time),scope:'health',reports};
 }
 const before=healthSample(1000),after=healthSample(1060,'200');
 let rating=model.radioHealth(after,before,1060);assert.equal(rating.tone,'good');assert.equal(rating.checks.length,10);
 assert.equal(model.radioHealth(after,null,1060).tone,'neutral','unknown counter lifetime');
 for(const [failed,tone] of [['1','good'],['2','fair'],['5','fair'],['6','weak']])assert.equal(model.radioHealth(healthSample(1060,'200',failed),before,1060).checks[0].tone,tone);
 assert.equal(model.radioHealth(healthSample(1060,'119'),before,1060).checks[0].tone,'neutral','small sample');
 assert.equal(model.radioHealth(healthSample(1060,'120'),before,1060).checks[0].tone,'good','minimum sample');
 assert.equal(model.radioHealth(after,before,1181).tone,'neutral','stale');
 assert.equal(model.radioHealth(after,before,1059).tone,'neutral','future timestamp');
 assert.equal(model.radioHealth({...after,started_at:undefined},before,1060).tone,'neutral','unverifiable collection window');
 for(const bad of [{...after,boot_id:'new-boot'},{...after,configuration:'changed'},{...after,configuration_stable:false},healthSample(1059,'200'),healthSample(1121,'200'),healthSample(1060,'1')])assert.equal(model.radioHealth(bad,before,1121).tone,'neutral');
 assert.equal(model.radioHealth(healthSample(1060,'120','21'),before,1060).checks[0].tone,'neutral','failures exceed interval attempts');
 assert.equal(model.radioHealth(healthSample(1060,'200','0','1'),before,1060).tone,'fair');
 assert.equal(model.radioHealth(healthSample(1060,'200','0','2'),before,1060).tone,'weak');
 const partial=healthSample(1060,'200');delete partial.reports.nr_rach;
 assert.equal(model.radioHealth(partial,before,1060).tone,'good','missing procedures do not veto qualified evidence');
 partial.reports.lte_rach.failures='9';assert.equal(model.radioHealth(partial,before,1060).tone,'weak','adverse qualified evidence remains visible');
 const hugeBefore=healthSample(1000,'9007199254740993'),hugeAfter=healthSample(1060,'9007199254741093','1');
 assert.equal(model.radioHealth(hugeAfter,hugeBefore,1060).checks[0].attempts,'100','exact 64-bit deltas');
 assert.equal(model.radioHealth({...after,reports:{}},before,1060).tone,'neutral');
 assert.equal(model.radioHealth(null,before,1060).tone,'neutral');
 assert(model.grade('rsrp',-90).explanation.includes('does not guarantee speed'));
 for(const [a,f,tone] of [['323','1','good'],['100','2','fair'],['100','6','weak'],['0','0','neutral'],['19','0','neutral'],['1','2','neutral']])assert.equal(model.historicalReliability(a,f).tone,tone);
 assert.equal(model.radioHealth(after,null,1060).checks[0].historical.tone,'good','history useful on first sample');
 assert.equal(model.radioHealth(after,null,1181).checks[0].historical.tone,'neutral','stale history neutral');
 const idle=healthSample(1060,'100');assert.equal(model.radioHealth(idle,before,1060).tone,'good','idle procedures do not block link-stability evidence');
 assert.equal(model.radioHealth(after,before,1060,'LTE').checks.find(c=>c.key==='nr_rach').tone,'neutral','inactive NR excluded from recent assessment');
 const native=rt.load('superconsole.native-radio');const perf=native.h('div',{},m.performance(sample(100),state,null));
 assert(perf.text.includes('4.00 Mbps'));assert(!perf.text.includes('configuration peak'));assert(!perf.text.includes('294'));assert(perf.find(n=>n.tag==='details'));
 const health={...sample(100),scope:'health',reports:{lte_rach:{attempts:'323',failures:'1'},lte_handover:{attempts:'16',failures:'0'},lte_rrc:{requests:'305',failures:'0',radio_link_failures:'0'},nr_rrc:{radio_link_failures:'0'},nr_rach:{attempts:'14',failures:'0'},scg:{changes:'12',failed_changes:'0',failures:'0'}}};
 const node=native.h('div',{},m.health(health,{events:[]},null));assert(node.text.includes('99.69%'));assert(node.text.includes('12 changes'));assert(node.find(n=>n.tag==='details'&&n.text.includes('Detailed radio counters')));
 const fresh={...health,observed_at:Math.floor(Date.now()/1000)};const compact=native.h('div',{},m.health(fresh,{events:[]},null));assert(compact.text.includes('Good'));assert.equal(compact.find(n=>(n.attrs.class||'').includes('sc-cellular-health-cards')).children.length,6);
 const visual=m.health({...health,observed_at:Math.floor(Date.now()/1000)},{events:[]},null);const visualRoot=native.h('div',{},visual);
 assert(visualRoot.find(n=>n.tag==='section'&&(n.attrs.class||'').includes('sc-health-card tone-good')));assert(visualRoot.find(n=>n.tag==='strong'&&(n.attrs.class||'').includes('sc-health-value tone-good')));assert(visualRoot.find(n=>n.tag==='svg'&&n.attrs['aria-hidden']==='true'));
 assert(visualRoot.text.includes('1 failure'));assert(!visualRoot.text.includes('1 failures'));assert(!visualRoot.text.includes('Recorded losses'));
 for(const [failed,tone,label] of [['0','good','Excellent'],['2','fair','Degraded'],['6','weak','Poor']]){const r={...health,observed_at:Math.floor(Date.now()/1000),reports:{...health.reports,lte_rach:{attempts:'100',failures:failed}}};const v=native.h('div',{},m.health(r,{events:[]},null));assert(v.find(n=>n.tag==='section'&&(n.attrs.class||'').includes('sc-health-card tone-'+tone)&&n.text.includes(label)));}
 const registered={ok:true,version:3,provider:'simulator',value:require('./fixtures/sim/sim-lte-ca-scc-not-contributing.json')};
 const liveLike={'superconsole.system.get_capabilities':env({contract:3,provider:'simulator',features:{status:{state:'supported'}}}),'superconsole.radio.get_status':registered,'superconsole.sim.get_status':env({status:'READY'}),'superconsole.cellular.get_connection':env({}),'network.interface.dump':{interface:[]},'superconsole.radio.get_exploration':()=>env(fresh)};
 const lr=runtime(liveLike),lv=lr.load('view.superconsole.cellular-network'),lp=lv.render(await lv.load());await settle(25);lp.find(n=>n.attrs['data-tab-title']==='Health & Events').listeners['cbi-tab-active']();await settle(25);assert(lp.find(n=>(n.attrs.class||'').includes('sc-health-connection')).text.includes('Registered'));assert(!lp.find(n=>(n.attrs.class||'').includes('sc-health-connection')).text.includes('Unavailable'));assert(lp.text.includes('Inactive'));assert(!/(?:^|\s)null(?:\s|$)/.test(lp.text));
 const reports={'superconsole.radio.get_exploration':({scope})=>env(scope==='health'?health:{...sample(100),scope}), 'superconsole.system.get_capabilities':env({contract:3,provider:'simulator',features:{status:{state:'supported'}}}), 'superconsole.radio.get_status':{ok:false},'superconsole.sim.get_status':env({status:'READY',iccid:'894400001234567890',imsi:'234100001234567'}),'superconsole.cellular.get_connection':env({automatic_apn:true,network_apn:'actual.test',saved_apn:'saved.test',authentication:'None'}),'network.interface.dump':{interface:[]}};
 const timers=[];const pageRT=runtime(reports,{builtins:{poll:{add:(fn,seconds)=>timers.push({fn,seconds})}}}),v=pageRT.load('view.superconsole.cellular-network'),root=v.render(await v.load());await settle(25);
 assert(!pageRT.calls.includes('superconsole.radio.get_exploration'),'no hidden tab reads');assert(!pageRT.calls.some(x=>x.startsWith('poll:')),'no background polling');
 assert(root.text.includes('Automatic APN · No manual override'));assert(root.text.includes('actual.test'));assert(root.text.includes('Configured APN'));assert(!root.text.includes('894400001234567890'));assert(root.text.includes('•••• 7890'));
 const pane=root.find(n=>n.attrs['data-tab-title']==='Performance');pane.listeners['cbi-tab-active']();await settle(25);assert(pageRT.calls.includes('superconsole.radio.get_exploration'));assert(root.text.includes('Radio traffic distribution'));
 const hp=root.find(n=>n.attrs['data-tab-title']==='Health & Events');hp.listeners['cbi-tab-active']();await settle(25);assert(root.text.includes('99.69%'));assert(root.text.includes('Detailed radio counters'));assert(!pageRT.calls.some(x=>x.startsWith('poll:')));
 const grid=root.find(n=>(n.attrs.class||'').includes('sc-cellular-health-cards'));assert.equal(grid.children.length,6,'original six cards only');
 assert(!root.text.includes('Reliability in the observation interval'));assert(!root.text.includes('Overall radio health'));
 const auto=root.find(n=>n.tag==='input'&&n.attrs.type==='checkbox');assert(auto);assert.equal(timers[0].seconds,15);
 const count=()=>pageRT.calls.filter(c=>c==='superconsole.radio.get_exploration').length;
 const originalNow=Date.now,initial=count();let clock=originalNow();Date.now=()=>clock;
 try {
  clock+=80000;await timers[0].fn();await settle(10);assert.equal(count(),initial,'auto disabled by default');
  auto.checked=true;await timers[0].fn();await settle(20);assert.equal(count(),initial+1,'visible Health auto refresh');
  clock+=15000;await timers[0].fn();await settle(10);assert.equal(count(),initial+1,'Health interval is 75 seconds');
  const modem=root.find(n=>n.attrs['data-tab-title']==='Modem & SIM');modem.listeners['cbi-tab-active']();clock+=80000;await timers[0].fn();assert.equal(count(),initial+1,'no polling on other tabs');
  pane.listeners['cbi-tab-active']();await settle(20);clock+=16000;await timers[0].fn();await settle(20);assert.equal(count(),initial+2,'Performance interval is 15 seconds');
  root.isConnected=false;clock+=80000;await timers[0].fn();assert.equal(count(),initial+2,'no reads after navigation');
 } finally { Date.now=originalNow; }
 assert(!/undefined|NaN|\[object Object\]|(?:^|\s)null(?:\s|$)/.test(root.text));
 const carriersRT=runtime(reports),cv=carriersRT.load('view.superconsole.carriers'),cr=cv.render(await cv.load());await settle(15);
 assert(!carriersRT.calls.includes('superconsole.radio.get_exploration'),'grant diagnostics are opt-in');assert(cr.text.includes('uplink grant activity'));
 const menu=JSON.parse(require('fs').readFileSync(require('path').join(__dirname,'../root/usr/share/luci/menu.d/luci-app-superconsole.json')));assert(!Object.values(menu).some(e=>e.title&&e.title.includes('Temporary')));
 console.log('Permanent cellular views: exact counters, reliability validity, visual volume, six cards, tab-scoped optional refresh, masking, diagnostics placement and bookmark aliases passed');
})().catch(e=>{console.error(e);process.exit(1);});
