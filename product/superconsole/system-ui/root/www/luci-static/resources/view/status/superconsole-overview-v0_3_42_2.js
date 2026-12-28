// Native Overview includes, grouped with LuCI's standard tab control.
// LuCI, Copyright 2008-2024 Jo-Philipp Wich; Apache-2.0.
'use strict';
'require view';
'require dom';
'require poll';
'require fs';
'require network';
'require ui';
'require session';
function startFirmwareCheck(include) {
 // The native include shows a preference dialog or notification. It has no card,
 // and platforms without Attended Sysupgrade configuration can skip it.
 Promise.resolve().then(function(){return include.load();}).then(function(data){
  include.render(data);
  if(typeof include.oneshot==='function')return include.oneshot(data);
 }).catch(function(){});
}
function startPolling(includes,containers) {
 var pending=[],cachePending;
 var step=function(){
  // Cache refresh and optional native includes must not gate unrelated cards.
  // A pending section retains one request; the native poll can refresh others.
  if(!cachePending)cachePending=Promise.resolve().then(function(){return network.flushCache();}).catch(function(){}).then(function(){cachePending=null;});
  includes.forEach(function(include,i){
   if(pending[i])return;
   pending[i]=Promise.resolve().then(function(){return include.scOverviewDSL?network.getDSLModemType():true;}).then(function(supported){
    if(!supported){containers[i].scSection.style.display='none';dom.content(containers[i],[]);return;}
    return Promise.resolve().then(function(){return typeof include.load==='function'?include.load():null;}).then(function(result){
    include.failed=false;
    var content=typeof include.render==='function'?include.render(result):include.content;
    if(content!=null){containers[i].scSection.style.display='';containers[i].scLoaded=true;dom.content(containers[i],content);}
    else{containers[i].scSection.style.display='none';dom.content(containers[i],[]);}
    });
   }).catch(function(){
    include.failed=true;
    // An unavailable reading is not evidence that optional hardware is absent.
    containers[i].scSection.style.display='';
    dom.content(containers[i],E('p',{'class':'alert-message warning'},_('Readings unavailable. Retrying automatically.')));
   }).then(function(){pending[i]=null;});
  });
 };
 step();poll.add(step);
}
return view.extend({
 load:function(){
  if(!session.getLocalData('superconsole-menu-v4')){
   var cached=session.getLocalData('menu');ui.menu.flushCache();session.setLocalData('superconsole-menu-v4',true);
   if(cached){window.location.reload();return Promise.resolve([]);}
  }
  return L.resolveDefault(fs.list('/www'+L.resource('view/status/include')),[]).then(function(entries){
  var names=entries.filter(function(e){return e.type==='file'&&/\.js$/.test(e.name)&&!['30_network.js','40_dhcp.js'].includes(e.name);}).map(function(e){return e.name;});
  // These shared cards do not depend on optional native include files existing.
  ['20_memory.js','25_storage.js'].forEach(function(n){if(!names.includes(n))names.push(n);});
  return Promise.all(names.map(function(n){return'view.status.include.'+n.replace(/\.js$/,'');}).sort().map(function(n){
   var name={'view.status.include.20_memory':'resources','view.status.include.25_storage':'storage'}[n];
   return L.require(name?'status.superconsole-overview-'+name+'-v0_3_42_2':n).then(function(include){
    if(n==='view.status.include.29_ports')include.title=_('Ports');
    include.scOverviewGroup=name==='resources'?'resources':'device';
    include.scOverviewSlot={'view.status.include.10_system':'system','view.status.include.25_storage':'storage','view.status.include.29_ports':'ports','view.status.include.60_wifi':'wireless'}[n]||'extra';
    include.scOverviewDSL=n==='view.status.include.50_dsl';
    include.scOverviewFirmwareCheck=n==='view.status.include.11_upgrades';
    include.scOverviewRequired=name==='resources'||name==='storage'||n==='view.status.include.10_system';return include;
   });
  }));
 });},
 render:function(includes){
  var order={system:0,ports:1,storage:2,wireless:3,extra:4};
  includes=includes.slice().sort(function(a,b){return(a.scOverviewGroup==='resources'?-1:order[a.scOverviewSlot])-(b.scOverviewGroup==='resources'?-1:order[b.scOverviewSlot]);});
  var panes=[E('div',{'data-tab':'resources','data-tab-title':_('Resources')}),E('div',{'data-tab':'device','data-tab-title':_('Device & Firmware')})];
  var left=E('div',{'class':'sc-overview-device-column'});
  var right=E('div',{'class':'sc-overview-device-column'});
  var device=E('div',{'class':'sc-overview-device-grid'},[left,right]);
  var layout=E('style',{},
   '.sc-storage-details{container:sc-storage/inline-size}.sc-storage-details>.sc-resource-volume{display:grid;grid-template-columns:minmax(0,1fr);gap:.5rem 1rem}.sc-storage-usage,.sc-storage-metadata{min-width:0;overflow-wrap:anywhere}.sc-storage-metadata .sc-overview-note:first-child{margin-top:0}.sc-storage-metadata .sc-overview-note:last-child,.sc-storage-usage .sc-overview-note:last-child{margin-bottom:0}@container sc-storage (min-width:32rem){.sc-storage-details>.sc-resource-volume{grid-template-columns:minmax(0,1.15fr) minmax(0,1fr)}}'+
   '.sc-overview-device-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:1rem;align-items:start}'+
   '.sc-overview-device-column{display:grid;grid-template-columns:minmax(0,1fr);gap:1rem}'+
   '.sc-overview-device-grid>.cbi-section,.sc-overview-device-column>.cbi-section{min-width:0;margin:0}'+
   '.sc-overview-slot-extra{grid-column:1/-1}'+
   '@media(max-width:800px){.sc-overview-device-grid{grid-template-columns:minmax(0,1fr)}}');
  panes[1].appendChild(device);
  var columns={system:left,ports:left,storage:right,wireless:right},polled=[],containers=[];
  includes.forEach(function(include){
   if(include.scOverviewFirmwareCheck){startFirmwareCheck(include);return;}
   var title=include.title!=null?include.title:String(include).replace(/^\[ViewStatusInclude\d+_(.+)Class\]$/,function(m,n){return n.replace(/(^|_)(.)/g,function(m,s,c){return(s?' ':'')+c.toUpperCase();});});
   var container=E('div',{},E('p',{},_('Loading…'))),section=E('div',{'class':'cbi-section sc-overview-slot-'+include.scOverviewSlot,'data-overview-slot':include.scOverviewSlot,style:include.scOverviewRequired?'':'display:none'},[title!==''?E('h3',{},title):'',container]);
   var group=include.scOverviewGroup==='resources'?panes[0]:columns[include.scOverviewSlot]||device;
   group.appendChild(section);container.scSection=section;containers.push(container);polled.push(include);
  });
  var tabs=E('div',{},panes),root=E('div',{'class':'sc-overview'},[layout,tabs,E('p',{},E('a',{href:L.url('admin/status/network')},_('Live interfaces and leases → Status → Network')))]);
  // Initialise once. Polling updates only include bodies, preserving the native
  // tab nodes, current selection and LuCI's own remembered-tab behaviour.
  ui.tabs.initTabGroup(panes);startPolling(polled,containers);return root;
 },handleSaveApply:null,handleSave:null,handleReset:null
});
