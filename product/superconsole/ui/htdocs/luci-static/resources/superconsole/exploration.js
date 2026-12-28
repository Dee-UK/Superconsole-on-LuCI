'use strict';
'require baseclass';
'require rpc';
'require superconsole.model as model';
'require superconsole.native-radio as native';

// Common read-only metrics for Cellular Network and Carrier Detail.
var getObservation=rpc.declare({object:'superconsole.radio',method:'get_exploration',params:['scope'],reject:true,timeout:60000});
var h=native.h;
var windows={},lastProvider=null;
function shown(v){return v==null?'Not reported':String(v);}
function rate(v){return typeof v==='number'&&Number.isFinite(v)?v.toFixed(2)+' Mbps':'Not reported';}
function title(s){return s.replace(/_/g,' ').replace(/^./,function(c){return c.toUpperCase();});}
function table(headers,rows){return h('div',{class:'sc-table-wrap'},h('table',{},
 h('thead',{},h('tr',{},headers.map(function(x){return h('th',{},x);}))),
 h('tbody',{},rows.length?rows.map(function(row){return h('tr',{},row.map(function(x){return h('td',{},shown(x));}));}):h('tr',{},h('td',{colspan:headers.length},'No measurements reported.')))));}
function panel(name,note,body){return native.panel(name,note,body);}
function metric(name,value,note){return h('section',{class:'cbi-section'},h('h3',{},name),h('strong',{style:'font-size:2rem'},shown(value)),h('p',{},note));}
function safe(reply){return reply&&reply.ok===true&&reply.value&&reply.value.schema===1?reply.value:null;}
function decimal(s){return typeof s==='string'&&/^(0|[1-9][0-9]{0,19})$/.test(s)?s:null;}
function delta(a,b){
 if(!decimal(a)||!decimal(b)||typeof BigInt!=='function')return null;
 var d=BigInt(a)-BigInt(b);return d>=BigInt(0)?d.toString():null;
}
function interval(current,previous){
 if(!current||!previous||current.boot_id!==previous.boot_id||current.observed_at<=previous.observed_at||current.started_at<previous.observed_at||current.observed_at-previous.observed_at>120)return null;
 return current.observed_at-previous.observed_at;
}
function observe(reply,radio){
 if(reply&&lastProvider&&lastProvider!==reply.provider)windows={};
 if(reply)lastProvider=reply.provider;
 var report=safe(reply),key=(reply&&reply.provider||'unavailable')+':'+(report&&report.scope||'unknown');
 var state=windows[key]||(windows[key]={events:[]});
 if(!report){Object.keys(windows).forEach(function(k){windows[k].previous=null;windows[k].prior=null;windows[k].delta=null;windows[k].seconds=null;});return state;}
 var previous=state.previous,seconds=interval(report,previous);
 state.seconds=seconds;state.delta=null;
 if(seconds&&report.configuration_stable&&previous.configuration_stable&&report.configuration===previous.configuration&&report.reports.rlc&&previous.reports.rlc){
  var d={},valid=true;['lte_dl','lte_ul','nr_dl','nr_ul'].forEach(function(k){d[k]=delta(report.reports.rlc[k],previous.reports.rlc[k]);if(d[k]==null)valid=false;});
  if(valid)state.delta=d;
 }
 var normalized=radio?model.radio({ok:true,value:radio}):null;
 if(normalized&&normalized.available){
  var cell=normalized.primary||{},op=normalized.operator||{};
  var context=[normalized.connectionState,normalized.mode,op.name,cell.band,cell.pci,cell.channel].map(shown).join(' · ');
  if(!previous||previous.boot_id!==report.boot_id)state.events=[];
  if(!state.events.length||state.events[state.events.length-1].context!==context)state.events.push({at:normalized.observedAt||report.observed_at,context:context,summary:(normalized.connectionState==='registered'?'Registered':title(normalized.connectionState||'unavailable'))+' — '+(op.name||'Network unavailable')+' '+(normalized.mode||''),detail:[cell.band,cell.pci!=null?'PCI '+cell.pci:null,cell.channel!=null?'Channel '+cell.channel:null].filter(Boolean).join(' · ')});
  if(state.events.length>30)state.events.shift();
 }
 // Keep at most one previous sample per provider and page; never persist modem data.
 state.prior=previous;state.previous=report;return state;
}

function details(name,body){return h('details',{class:'sc-cellular-details'},h('summary',{},name),body);}
function integer(v){return decimal(v)&&typeof BigInt==='function'?BigInt(v):null;}
function add(a,b){a=integer(a);b=integer(b);return a!=null&&b!=null?(a+b).toString():null;}
function bytes(v){
 var n=integer(v);if(n==null)return 'Unavailable';
 var units=['B','kB','MB','GB','TB','PB','EB'],unit=BigInt(1),i=0;
 while(i<units.length-1&&n>=unit*BigInt(1000)){unit*=BigInt(1000);i++;}
 if(!i)return n.toString()+' B';
 var q=(n*BigInt(100)+unit/BigInt(2))/unit;
 return (q/BigInt(100)).toString()+'.'+(q%BigInt(100)).toString().padStart(2,'0')+' '+units[i];
}
function share(part,total){var p=integer(part),t=integer(total);return p!=null&&t!=null&&t>BigInt(0)?Number(p*BigInt(10000)/t)/100:null;}
function distribution(name,lte,nr){
 var total=add(lte,nr),lp=share(lte,total),np=share(nr,total);
 return h('div',{class:'sc-cellular-distribution'},h('h4',{},name),h('strong',{class:'sc-cellular-volume'},bytes(total)),
  lp==null?h('p',{},total==='0'?'No radio bytes recorded.':'Distribution unavailable.'):
  h('div',{},h('div',{class:'sc-cellular-stack',role:'img','aria-label':name+': LTE '+lp.toFixed(1)+'%, NR '+np.toFixed(1)+'%'},
   h('span',{class:'is-lte',style:'width:'+lp+'%'}),h('span',{class:'is-nr',style:'width:'+np+'%'})),
   h('div',{class:'sc-cellular-legend'},h('span',{},'LTE '+lp.toFixed(1)+'% · '+bytes(lte)),h('span',{},'NR '+np.toFixed(1)+'% · '+bytes(nr)))));
}
function performance(report,state,radio){
 var q=report.reports,l=q.lte_rate,n=q.nr_rate,complete=l&&n;
 var normalized=radio?model.radio({ok:true,value:radio}):null;
 var inactiveNR=normalized&&normalized.available&&normalized.connected&&normalized.mode==='LTE';
 function peaks(direction){return 'Retained peaks: LTE '+(l?rate(l['retained_'+direction+'_peak_mbps']):'unavailable')+' · NR '+(n?rate(n['retained_'+direction+'_peak_mbps']):'unavailable');}
 var rows=[],rlc=q.rlc||{};
 ['lte','nr'].forEach(function(rat){var dl=state.delta&&state.delta[rat+'_dl'],ul=state.delta&&state.delta[rat+'_ul'];rows.push([rat.toUpperCase(),dl!=null?rate(Number(dl)*8/state.seconds/1000000):null,ul!=null?rate(Number(ul)*8/state.seconds/1000000):null]);});
 return [h('div',{class:'sc-cellular-grid'},metric('Scheduled downlink',complete?rate(l.dl_mbps+n.dl_mbps):null,peaks('dl')),metric('Scheduled uplink',complete?rate(l.ul_mbps+n.ul_mbps):null,peaks('ul'))),
 h('p',{class:'cbi-section-descr'},'Scheduled radio rates are not internet throughput. Per-RAT peaks have an unknown lifetime and are not a simultaneous aggregate maximum.'),
 panel('Radio traffic distribution','Accumulated modem RLC counters — observation lifetime not established. Radio-layer work, not billed WAN usage.',h('div',{class:'sc-cellular-grid'},distribution('Downlink',rlc.lte_dl,rlc.nr_dl),distribution('Uplink',rlc.lte_ul,rlc.nr_ul))),
 panel('Scheduled throughput by RAT',null,table(['Radio','Downlink','Uplink'],[['LTE',l&&rate(l.dl_mbps),l&&rate(l.ul_mbps)],['NR',inactiveNR?'Inactive':n&&rate(n.dl_mbps),inactiveNR?'Inactive':n&&rate(n.ul_mbps)]])),
 panel('Interval radio traffic rates',state.delta?'Measured over '+state.seconds+' seconds between snapshots.':'Refresh again within 120 seconds for an interval. Missing reads, resets or changed configuration discard the interval.',table(['Radio','Downlink','Uplink'],rows)),
 details('Technical details — radio counters',table(['Direction','Exact accumulated byte counter','Interval bytes'],['lte_dl','lte_ul','nr_dl','nr_ul'].map(function(k){return[k.replace('_',' ').toUpperCase(),rlc[k],state.delta&&state.delta[k]];})))];
}
function success(attempts,failures){
 var a=integer(attempts),f=integer(failures);if(a==null||f==null||a===BigInt(0)||f>a)return null;
 var q=((a-f)*BigInt(10000)+a/BigInt(2))/a;return (Number(q)/100).toFixed(2)+'%';
}
function health(report,state,radio){
 var current=radio?model.radio({ok:true,value:radio}):null;
 var interpretation=model.radioHealth(report,state.prior,Date.now()/1000,current&&current.available?current.mode:null);
 var q=report.reports,counters=[],seconds=interval(report,state.prior),old=state.prior&&state.prior.reports||{};
 ['lte_rach','nr_rach','lte_handover','nr_handover','lte_rrc','nr_rrc','scg'].forEach(function(group){Object.keys(q[group]||{}).forEach(function(k){counters.push([title(group),title(k),q[group][k],k!=='connection_time_raw'&&seconds&&old[group]?delta(q[group][k],old[group][k]):null]);});});
 var l=q.lte_rrc||{},n=q.nr_rrc||{},scg=q.scg||{},failures=add(l.radio_link_failures,n.radio_link_failures);
 var bler=[];['lte_bler','nr_bler'].forEach(function(k){(q[k]||[]).forEach(function(d){bler.push([k==='lte_bler'?'LTE':'NR',d.direction,(d.values_raw||[]).length,(d.initial_raw||[]).join(', ')||null,(d.values_raw||[]).join(', ')||'Empty membership']);});});
 var checks={};interpretation.checks.forEach(function(c){checks[c.key]=c;});
 function statusIcon(kind){
  var svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),path=document.createElementNS('http://www.w3.org/2000/svg','path');
  svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');svg.setAttribute('class','sc-health-icon');
  var circle='M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z ';
  path.setAttribute('d',kind==='warning'?'M12 3 22 21H2ZM12 9v5m0 3v.1':circle+({check:'m-14 0 3 3 6-6',cross:'M9 9l6 6m0-6-6 6',pause:'M9 8v8m6-8v8',info:'M12 11v6m0-10v.1'}[kind]||'M8 12h8'));
  svg.appendChild(path);return svg;
 }
 function countText(v,one,many){return decimal(v)?v+' '+(v==='1'?one:(many||one+'s')):'—';}
 function badge(v){return h('span',{class:'sc-health-status tone-'+v.tone},v.label);}
 function recent(keys){
  if(!interpretation.seconds)return null;
  var v=keys.map(function(k){return checks[k];}).filter(function(c){return c&&c.tone!=='neutral';});
  if(!v.length)return null;
  return v.reduce(function(a,b){var rank={good:0,fair:1,weak:2};return rank[b.tone]>rank[a.tone]?b:a;});
 }
 function card(name,value,note,key,extra,inactive){
  var check=checks[key],history=check&&check.historical||{tone:'neutral',label:'Insufficient Data',icon:'info'},r=recent(extra||[key]);
  if(key==='link_losses'&&failures==='0'&&Date.now()/1000-report.observed_at<=120)history={tone:'good',label:'No losses',icon:'check'};
  if(inactive){history={tone:'neutral',label:'Inactive',icon:'pause'};r=null;}
  var tone=r&&r.tone==='weak'?'weak':r&&r.tone==='fair'&&history.tone!=='weak'?'fair':history.tone;
  var icon=tone==='weak'?'cross':tone==='fair'?'warning':history.icon;
  return h('section',{class:'cbi-section sc-health-card tone-'+tone},h('div',{class:'sc-health-title'},h('h3',{},name),statusIcon(icon)),
   h('strong',{class:'sc-health-value tone-'+history.tone},value==null?'—':value),badge(history),h('p',{class:'sc-health-meta'},note),
   r?h('p',{class:'sc-health-recent'},'Recent ',badge({tone:r.tone,label:r.tone==='good'?'Good':r.tone==='fair'?'Degraded':'Poor'})):null);
 }
 var nrInactive=current&&current.available&&current.mode==='LTE';
 function access(name,key,inactive){var v=q[key]||{};return card(name,success(v.attempts,v.failures),countText(v.attempts,'attempt')+' · '+countText(v.failures,'failure'),key,null,inactive);}
 var connection=current&&current.available?({registered:'Registered',searching:'Searching',denied:'Registration denied',no_service:'No service'}[current.connectionState]||'Unavailable'):'Unavailable';
 var connected=current&&current.available&&current.connected,connectionTone=connected?'good':current&&current.connectionState==='denied'?'weak':'neutral';
 return [h('div',{class:'sc-health-connection tone-'+connectionTone},statusIcon(connected?'check':connectionTone==='weak'?'cross':'info'),h('strong',{},connection),current&&current.mode?h('span',{},current.mode):null),
 h('h3',{class:'sc-health-heading'},'Reliability history'),
 h('div',{class:'sc-cellular-grid sc-cellular-health-cards'},access('LTE random access success','lte_rach'),access('LTE handover success','lte_handover'),card('LTE connection failures',l.failures,countText(l.requests,'connection request'),'lte_rrc'),card('Radio link failures',failures,'LTE '+shown(l.radio_link_failures)+' · NR '+shown(n.radio_link_failures),'link_losses',['lte_rrc_stability','nr_rrc_stability']),access('NR random access success','nr_rach',nrInactive),card('NR secondary cell group',decimal(scg.changes)?countText(scg.changes,'change'):null,countText(scg.failed_changes,'failed change')+' · '+countText(scg.failures,'failure'),'scg',null,nrInactive)),
 panel('Connection events','Changes seen during this session.',
 h('ol',{class:'sc-cellular-events'},state.events.length?state.events.map(function(event){return h('li',{},h('strong',{},event.summary||event.context),event.detail?h('p',{},event.detail):null,h('p',{},new Date(event.at*1000).toLocaleTimeString()+' · Observed registration state'));}):h('li',{},'No connection observations available.'))),
 details('How health is assessed',h('div',{},h('p',{},'History uses accumulated statistics; the accumulation period is unknown. Current registration is separate. Zero link-loss totals mean no losses recorded; nonzero totals need an observation interval for a severity rating. Historical success/failure ratios use the existing thresholds. At least 20 attempts are needed: up to 1% failed is green, over 1% through 5% amber, above 5% red. Smaller, inconsistent, missing or stale samples stay neutral. Zero failures with enough attempts is Excellent; other qualified green ratios are Good. Amber is Degraded and red is Poor. Grey means Inactive or Insufficient Data.'),h('p',{},'Recent labels use continuous, stable same-boot samples 60–120 seconds apart and the same reliability thresholds. Link losses: none is green, up to one per minute amber, more red. Idle or inactive procedures do not lower the assessment of other available evidence. Counter resets and configuration changes discard the recent interval. These are product guidelines, not formal standards.'),h('p',{},'Current connection state is shown separately. Historical reliability and recent radio health do not guarantee Internet reachability. Automatic refresh is optional: Performance every 15 seconds, Health every 75 seconds, only while that tab and browser page are visible.'))),
 details('Detailed radio counters',h('div',{},h('p',{},'LTE connection time is raw; its unit is not established.'),table(['Group','Statistic','Accumulated counter','Since previous sample'+(seconds?' ('+seconds+' s)':'')],counters))),
 details('Engineering diagnostics — raw BLER',h('div',{},h('p',{},'Scale, averaging window and carrier association remain unqualified. Raw directional lists are not percentages and are not assigned to Carrier Detail.'),table(['Radio','Direction','Entries','Initial BLER (raw)','BLER (raw)'],bler))),
 h('p',{},'Native service failures and recovery actions: ',h('a',{href:L.url('admin/status/logs')},'Open System Log →'))];
}
function read(scope){return getObservation(scope).catch(function(e){return{ok:false,error:{message:e&&e.message||'Observation service unavailable'}};});}
function grantsPanel(){
 var body=h('div',{},h('p',{},'Open to read a timestamped modem grant sample. Carrier Detail’s regular refresh does not poll this diagnostic.')),loaded=false,busy=false;
 var root=details('Technical details — uplink grant activity',h('div',{},h('p',{},'Grant observations are sampled and can decrease. They are not byte totals or layer counts.'),h('button',{class:'cbi-button',onclick:refresh},'Refresh grant observations'),body));
 function refresh(){if(busy)return Promise.resolve();busy=true;return read('performance').then(function(reply){var r=safe(reply);if(!r){body.replaceChildren(native.message('Grant observations are unavailable.','error'));return;}
 loaded=true;body.replaceChildren(table(['Carrier','Uplink activity','UL grant observations','DL grant observations'],(r.reports.grants||[]).map(function(g){return[g.role,g.ul_unavailable_reason==='supplemental_downlink'?'Not applicable (SDL)':decimal(g.ul_grants)?(g.ul_grants!=='0'?'Reported':'None in sample'):'Not reported',g.ul_grants,g.dl_grants];})),h('p',{},'Sampled '+new Date(r.observed_at*1000).toLocaleTimeString()));}).finally(function(){busy=false;});}
 root.addEventListener('toggle',function(){if(root.open&&!loaded)refresh();});root.appendChild(h('style',{},css));return root;
}
var css='.sc-cellular-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem}.sc-cellular-details{margin:1rem 0;padding:1rem;border:1px solid #ccd6e2;border-radius:12px}.sc-cellular-details summary{cursor:pointer;font-weight:600}.sc-cellular-volume{font-size:1.8rem}.sc-cellular-stack{display:flex;height:1.2rem;overflow:hidden;border-radius:9px;background:#e5eaf0;margin:.6rem 0}.sc-cellular-stack .is-lte{background:#1268d8}.sc-cellular-stack .is-nr{background:#299e8f}.sc-cellular-legend{display:flex;gap:1rem;flex-wrap:wrap}.sc-cellular-events li{padding:.5rem 0}.sc-cellular-grid .cbi-section{margin:0}.sc-cellular-distribution{padding:1rem}.sc-cellular-grid .cbi-section h3{min-height:2.3em}@media(max-width:650px){.sc-cellular-grid{grid-template-columns:1fr}}';
return baseclass.extend({read:read,safe:safe,observe:observe,delta:delta,interval:interval,performance:performance,health:health,grantsPanel:grantsPanel,bytes:bytes,success:success,css:css});
