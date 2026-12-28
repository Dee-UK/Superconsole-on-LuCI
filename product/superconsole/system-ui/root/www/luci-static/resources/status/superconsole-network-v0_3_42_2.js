'use strict';
'require baseclass';
'require rpc';
'require status.superconsole-overview-data-v0_3_42_2 as source';
'require status.superconsole-overview-wan-v0_3_42_2 as wan';
'require status.superconsole-overview-leases-v0_3_42_2 as leases';
var dump=rpc.declare({object:'network.interface',method:'dump',expect:{}});
function unavailable(){return{ok:false,session:{status:'unavailable'},handoff:{status:'unavailable'},lease:{status:'unavailable'}};}
function snapshot(v){
 if(!v||typeof v!=='object'||!v.session||!v.handoff||!v.lease)return unavailable();
 if(router(v))return Object.assign({},v,{lease:{status:'not_applicable'}});
 if(!current(v))return Object.assign({},v,{lease:{status:['stale','down'].includes(v.session.status)?v.session.status:'unavailable'}});
 return v;
}
function section(title,body){return E('div',{'class':'cbi-section'},[E('h3',{},title),body]);}
function style(){return E('style',{},'.sc-network-status .sc-overview-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:1rem;margin:1rem 0}.sc-network-status .sc-overview-card{border:1px solid var(--border-color,#d6dce5);border-radius:.6rem;padding:1rem;min-width:0}.sc-network-status .sc-overview-label{font-size:.85em;opacity:.8;margin-bottom:.4rem}.sc-network-status .sc-overview-value{font-size:1.45em;font-weight:650;overflow-wrap:anywhere}.sc-network-status .sc-overview-note{font-size:.9em;opacity:.8}.sc-network-status .sc-overview-pill{display:inline-block;border:1px solid currentColor;border-radius:2em;padding:.15em .65em;margin-left:.6em;color:#26736b}.sc-network-status .sc-overview-warn{color:#946200}.sc-network-status .sc-overview-table{overflow-x:auto}.sc-network-status .table{width:100%}');}
function cell(v,header){return E(header?'th':'td',{'class':header?'th':'td'},v);}
function router(v){return v.session.status==='up'&&v.session.operating_mode==='router';}
function current(v){return v.session.status==='up'&&!router(v)&&v.handoff.status==='current';}
function stamp(v){return E('p',{'class':'sc-overview-note'},typeof v.sampled_at==='number'?_('Native session sampled %s').format(new Date(v.sampled_at*1000).toLocaleTimeString()):_('Native session sample unavailable'));}
function address(list,max){return(Array.isArray(list)?list:[]).filter(function(a){return a&&typeof a.address==='string'&&typeof a.mask==='number'&&a.mask>=0&&a.mask<=max;}).map(function(a){return a.address+'/'+a.mask;});}
function interfacesTable(result){
 if(!result||!Array.isArray(result.interface))return E('p',{'class':'alert-message warning'},_('Interface source unavailable. Previous interface rows are hidden.'));
 var priority=['lan','wan','sc_handoff','wan6'];
 var rows=result.interface.filter(function(i){return i&&typeof i.interface==='string'&&i.interface!=='loopback';}).slice(0,256).sort(function(a,b){var x=priority.indexOf(a.interface),y=priority.indexOf(b.interface);return(x<0?99:x)-(y<0?99:y)||a.interface.localeCompare(b.interface);});
 if(!rows.length)return E('p',{},_('The native interface read succeeded but returned no interface records.'));
 var role={lan:_('Private management LAN'),wan:_('WAN'),sc_handoff:_('Runtime public handoff'),wan6:_('Saved IPv6 client')};
 return E('div',{'class':'sc-overview-table'},E('table',{'class':'table'},[
  E('tr',{'class':'tr table-titles'},[_('Interface / role'),_('State'),_('Device'),_('Addresses'),_('Uptime')].map(function(t){return cell(t,true);}))
 ].concat(rows.map(function(i){var addresses=address(i['ipv4-address'],32).concat(address(i['ipv6-address'],128)).concat(address((Array.isArray(i['ipv6-prefix-assignment'])?i['ipv6-prefix-assignment']:[]).map(function(p){return p&&p['local-address'];}),128));addresses=addresses.filter(function(a,k){return addresses.indexOf(a)===k;});return E('tr',{'class':'tr'},[
  cell(E('div',{},[E('strong',{},i.interface),E('div',{},i.proto==='cellular'||i.proto==='scpassthrough'?_('Cellular WAN'):role[i.interface]||_('Other interface'))])),
  cell(i.up===true?_('Up'):i.up===false?_('Down'):_('Not reported')),cell(i.l3_device||i.device||_('Not present')),
  cell(addresses.length?addresses.join(' · '):_('Not reported')),cell(typeof i.uptime==='number'&&i.uptime>=0?'%t'.format(i.uptime):'—')
 ]);}))));
}
return baseclass.extend({
 loadInterfaces:function(){return Promise.all([source.read().then(snapshot),dump().catch(function(){return null;})]);},
 loadDns:function(){return source.read().then(snapshot);},
 interfaces:function(data){var v=snapshot(data[0]);return E('div',{'class':'sc-network-status'},[
  style(),section(wan.title,wan.render(v)),section(_('Live interfaces'),E('div',{},[
   interfacesTable(data[1]),E('p',{'class':'sc-overview-note'},_('Read-only netifd observations. A saved alias or IPv6 client without a device does not by itself indicate cellular failure. Interface state alone does not verify a cellular session.')),
   E('a',{href:L.url('admin/network/network')},_('Configure interfaces →'))])),stamp(v)
 ]);},
 dns:function(value){var v=snapshot(value),r=v.resources||{},service=Array.isArray(r.services)?r.services.find(function(s){return s.name==='dnsmasq';}):null;
  var serviceState=r.availability&&r.availability.services&&service&&service.available?(service.registered?(service.running?_('Reported running'):_('Not running')):_('Not registered')):_('Service status unavailable');
  var active=router(v)||current(v);
 var dns=Array.isArray(v.session.dns)?v.session.dns:v.handoff.dns;
  return E('div',{'class':'sc-network-status'},[style(),section(_('DNS & DHCP service'),E('div',{},[
   E('div',{'class':'sc-overview-grid'},[
    E('div',{'class':'sc-overview-card'},[E('div',{'class':'sc-overview-label'},_('dnsmasq · native service report')),E('strong',{},serviceState)]),
    E('div',{'class':'sc-overview-card'},[E('div',{'class':'sc-overview-label'},_('Session DNS addresses')),E('strong',{},active?(Array.isArray(dns)&&dns.length?dns.join(' · '):_('Not reported')):_('Not verified'))])]),
   E('p',{'class':'sc-overview-note'},_('DNS servers come from the cellular session. No lookup is performed.')),
   E('a',{href:L.url('admin/network/dhcp')},_('Configure DHCP and DNS →'))])),router(v)?'':section(leases.title,leases.render(v)),stamp(v)]);
 }
});
