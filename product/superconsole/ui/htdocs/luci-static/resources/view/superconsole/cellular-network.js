'use strict';
'require view';
'require rpc';
'require ui';
'require poll';
'require superconsole.model as model';
'require superconsole.native-radio as native';
'require superconsole.exploration as metrics';

// Permanent common tabs; optional visible-tab refresh uses LuCI polling.
function soft(object, name, params) {
	var call = rpc.declare({ object: object, method: name, params: params || [], reject: true, timeout: 45000 });
	return function() {
		return call.apply(null, arguments).then(function(r) {
			if (!r || r.ok !== true) {
				var err = Error(r && r.error && (r.error.message || r.error.code) || 'Observation unavailable.');
				err.code = r && r.error && r.error.code;
				throw err;
			}
			return { value: r.value, provider: r.provider };
		}).catch(function(e) { return { error: model.backendError(object, name, e) }; });
	};
}
var getCapabilities = soft('superconsole.system', 'get_capabilities');
var getRadio = soft('superconsole.radio', 'get_status');
var getSession = rpc.declare({ object: 'superconsole.cellular', method: 'get_status' });
var getSim = soft('superconsole.sim', 'get_status');
var getConnection = soft('superconsole.cellular', 'get_connection');
var dumpInterfaces = rpc.declare({ object: 'network.interface', method: 'dump' });
var h = native.h, message = native.message;

function shown(v) { return v == null || v === '' || (Array.isArray(v) && !v.length) ? 'Not reported' : Array.isArray(v) ? v.join(', ') : String(v); }
function yes(v) { return v === true ? 'Yes' : v === false ? 'No' : 'Not reported'; }
function duration(s) {
	s = model.number(s);
	if (s == null) return null;
	var d = Math.floor(s / 86400), hr = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
	return (d ? d + 'd ' : '') + (d || hr ? hr + 'h ' : '') + m + 'm';
}
function section(title, body) { return h('div', { class: 'cbi-section' }, h('h3', {}, title), body); }
function table(headers, rows) {
	return h('div', { class: 'sc-table-wrap' }, h('table', {}, h('thead', {}, h('tr', {}, headers.map(function(t) { return h('th', {}, t); }))),
		h('tbody', {}, rows.length ? rows.map(function(r) { return h('tr', {}, r.map(function(v) { return h('td', {}, shown(v)); })); }) : h('tr', {}, h('td', { colspan: headers.length }, 'No entries reported.')))));
}
function pairs(rows) { return table([ 'Setting', 'Observed value' ], rows); }
function link(path, text) { return h('p', {}, h('a', { href: L.url(path) }, text)); }


function normalizeRadio(r){return r&&r.value?model.radio({ok:true,value:{ok:true,version:3,provider:r.provider,value:r.value}}):null;}
function details(title,body){return h('details',{class:'sc-cellular-details'},h('summary',{},title),body);}
function masked(value){
 if(typeof value!=='string')return null;
 var tail=value.match(/(\d{1,4})$/);return tail&&(/^\d{8,24}$/.test(value)||/[•…*]/.test(value))?'•••• '+tail[1]:null;
}
function modemTab(caps,radio,sim){
 var r=normalizeRadio(radio),v=sim&&sim.value||{},identity=[];
 if(caps&&caps.model)identity.push(['Model',caps.model]);
 if(caps&&caps.modem_platform)identity.push(['Modem platform',caps.modem_platform]);
 if(caps&&caps.firmware)identity.push(['Firmware',caps.firmware]);
 if(caps&&caps.provider)identity.push(['Radio provider',caps.provider+(caps.provider_version?' '+caps.provider_version:'')]);
 var rows=[];if(v.status)rows.push(['SIM state',v.status]);
 var network=r&&r.connected&&r.operator&&r.operator.name;
 if(network)rows.push(['Registered network',network]);
 else if(v.operator||v.plmn){var mark=v.plmn&&model.operatorMark({plmn:v.plmn});rows.push(['Selected network',v.operator||(mark&&mark.name)||v.plmn]);}
 var iccid=masked(v.iccid),imsi=masked(v.imsi);if(iccid)rows.push(['ICCID · masked',iccid]);if(imsi)rows.push(['IMSI · masked',imsi]);
 if(v.selection)rows.push(['Network selection',v.selection]);
 var numbers=Array.isArray(v.telephone_numbers)?v.telephone_numbers.filter(function(n){return typeof n==='string'&&/^\+?\d{1,20}$/.test(n);}):[];
 if(numbers.length)rows.push(['Telephone number',numbers.join(', ')]);
 return h('div',{class:'sc-cellular-grid'},section('Modem information',h('div',{},!caps?message('Device capabilities are temporarily unavailable. Refresh to retry.','error'):null,pairs(identity))),
  section('SIM information',h('div',{},sim&&sim.error?message(sim.error.message,'error'):null,pairs(rows),
   !iccid&&!imsi?h('p',{class:'cbi-section-descr'},'SIM identifiers are unavailable from this observation. No SIM absence is inferred.'):null,
   !numbers.length?h('p',{class:'cbi-section-descr'},'A telephone number is not supplied by every SIM.'):null)));
}
function connectionTab(current){
 var c=model.cellular({ok:true,value:current.session}),ifs=model.cellularInterfaces(current.dump);
 var connected=ifs.filter(function(i){return i.up;}),pending=ifs.some(function(i){return i.pending;});
 var state=connected.length?'Connected':pending?'Connecting':
  ifs.some(function(i){return i.handoffUnavailable;})?'IP handoff unavailable':
  !current.dump?'Session unavailable':c.available&&!c.ready?'Not ready · '+c.reasonLabel:
  !ifs.length?'Session unavailable':'Disconnected';
 var a=current.connection&&current.connection.value||{},rows=[];
 var selection=model.apnSelection(a);
 if(selection.mode)rows.push(['APN selection',selection.mode]);
 if(selection.active)rows.push([a.network_apn?'APN · network reported':'APN · active session',selection.active]);
 else if(selection.saved)rows.push(['APN · configured',selection.saved]);
 if(a.authentication)rows.push(['Authentication · configured',a.authentication]);
 var ipv4=connected.some(function(i){return i.ipv4.length>0;}),ipv6=connected.some(function(i){return i.ipv6.length>0;});
 if(ipv4||ipv6)rows.push(['Address families reported',ipv4&&ipv6?'IPv4 + IPv6':ipv4?'IPv4':'IPv6']);
 else if(a.protocol)rows.push(['IP family · network reported',a.protocol]);
 if(a.configured_protocol)rows.push(['IP family · configured',a.configured_protocol]);
 if(selection.active&&selection.saved&&selection.active!==selection.saved)rows.push(['Configured APN',selection.saved]);
 var technical=[['Session backend',c.backend],['Modem runtime',c.runtime],['Supported IP families',c.families],['Supported authentication',c.auth],['Multiple contexts capability',yes(c.multipleContexts)]];
 if(a.source)technical.push(['Connection observation source',a.source]);
 return h('div',{},section('Cellular connection',h('div',{},h('p',{class:'sc-cellular-connection-state'},state),
  !current.dump?message('Network interface status is unavailable.','error'):!ifs.length?message('No cellular interface was identified by the network service.'):table(['Interface','Mode','State','Cellular device','IPv4','IPv6','DNS','Interface uptime'],ifs.map(function(i){return[i.name,i.passthrough?'IP Passthrough':'Router',i.up?'Connected':i.pending?'Connecting':i.handoffUnavailable?'IP handoff unavailable':i.errors.length?i.errorLabels.join(', '):'Disconnected',i.device,i.ipv4,i.ipv6,i.dns,duration(i.uptime)];})),
  rows.length?pairs(rows):h('p',{},'APN and authentication observations are unavailable. Configured settings are not presented as a network-confirmed APN.'),
  current.connection&&current.connection.error?message(current.connection.error.message,'error'):null)),
  details('Technical details',h('div',{},!c.available?message('The cellular session service is temporarily unavailable.','error'):null,pairs(technical))),
  link('admin/network/network','Network interfaces, leases and routes →'),h('p',{class:'cbi-section-descr'},'An established data session does not by itself verify Internet reachability.'));
}
return view.extend({
 load:function(){return native.loadStyle();},
 render:function(css){
  var names=['Modem & SIM','Connection','Performance','Health & Events'],active=0,current={},body=[],basePending=null,observationPending=null;
  var reports={},states={},expiryToken=0,lastObservation={};
  var tabs=names.map(function(name,i){body[i]=h('div',{},h('p',{},'Select this tab to load observations.'));var pane=h('div',{'data-tab':'cellular_'+i,'data-tab-title':name},body[i]);
   pane.addEventListener('cbi-tab-active',function(){active=i;autoControl.hidden=i<2;autoControl.title=i===2?'Refresh Performance every 15 seconds':'Refresh Health every 75 seconds';if(i>=2)loadObservation(false);});return pane;});
  function draw(){
   // One local expiry redraw; never a modem read or a recurring poll.
   var token=++expiryToken,health=reports.health;
   var delay=health?(health.observed_at+120)*1000-Date.now():0;
   if(Number.isFinite(delay)&&delay>0&&delay<=120000)setTimeout(function(){if(token===expiryToken&&root.isConnected)draw();},delay+10);
   var caps=current.caps&&current.caps.value?model.capabilities({ok:true,value:current.caps.value}):null;
   body[0].replaceChildren(modemTab(caps,current.radio,current.sim));body[1].replaceChildren(connectionTab(current));
   [2,3].forEach(function(i){var scope=i===2?'performance':'health',report=reports[scope];if(!report)return;
    var radio=current.radio?{ok:!current.radio.error,version:3,value:current.radio.value,provider:current.radio.provider}:null;
    var nodes=i===2?metrics.performance(report,states[scope],radio):metrics.health(report,states[scope],radio);
    if(report.unavailable.length)nodes.push(message('Reports unavailable in this sample: '+report.unavailable.map(function(x){return x.replace(/_/g,' ');}).join(', ')));
    nodes.push(h('p',{class:'cbi-section-descr'},'Sampled '+new Date(report.observed_at*1000).toLocaleTimeString()+''));
    body[i].replaceChildren.apply(body[i],nodes.filter(function(n){return n!=null&&n!==false;}));
   });
  }
  function loadObservation(force){
   var scope=active===2?'performance':active===3?'health':null;if(!scope||(!force&&reports[scope]))return Promise.resolve();
   if(basePending)return basePending.then(function(){return loadObservation(force);});
   if(observationPending)return observationPending.then(function(){return loadObservation(false);});
   var index=active;lastObservation[scope]=Date.now();button.disabled=true;
   observationPending=metrics.read(scope).then(function(reply){var report=metrics.safe(reply);
    if(!report){delete reports[scope];metrics.observe(null,null);body[index].replaceChildren(message('Radio observations are unavailable. Refresh to retry.','error'));return;}
    return getRadio().then(function(radio){current.radio=radio;reports[scope]=report;states[scope]=metrics.observe(reply,radio.error?null:{ok:true,version:3,value:radio.value,provider:radio.provider});draw();});
   }).finally(function(){observationPending=null;button.disabled=false;});return observationPending;
  }
  function refreshAll(){
   if(basePending)return basePending;
   if(observationPending)return observationPending.then(refreshAll);
   button.disabled=true;
   basePending=getCapabilities().then(function(caps){current.caps=caps;var k=caps.value?model.capabilities({ok:true,value:caps.value}):null;
    return (k&&model.supported(k,'status')?getRadio():Promise.resolve(null)).then(function(radio){current.radio=radio;return getSim();});
   }).then(function(sim){current.sim=sim;return Promise.all([getSession().catch(function(){return{ok:false};}),dumpInterfaces().catch(function(){return null;}),getConnection()]);})
    .then(function(v){current.session=v[0];current.dump=Array.isArray(v[1])||Array.isArray(v[1]&&v[1].interface)?v[1]:null;current.connection=v[2];draw();})
    .finally(function(){basePending=null;button.disabled=false;});
   return basePending.then(function(){return loadObservation(true);});
  }
  var button=h('button',{type:'button',class:'cbi-button',onclick:refreshAll},'Refresh observations');
  var auto=h('input',{type:'checkbox'}),autoControl=h('label',{hidden:true},auto,' Auto refresh');
  var root=h('div',{class:'sc-radio-native'},h('style',{},css+'\n'+metrics.css),h('h2',{},'Cellular Network'),
   link('admin/telephony/cellular','Manage cellular settings →'),button,autoControl,h('div',{},tabs));
  poll.add(function(){
   if(!root.isConnected||document.visibilityState!=='visible'||!auto.checked||active<2||basePending||observationPending)return Promise.resolve();
   if(Date.now()-(lastObservation[active===2?'performance':'health']||0)<(active===2?15000:75000))return Promise.resolve();
   return loadObservation(true);
  },15);
  draw();ui.tabs.initTabGroup(tabs);refreshAll();return root;
 },handleSaveApply:null,handleSave:null,handleReset:null
});
