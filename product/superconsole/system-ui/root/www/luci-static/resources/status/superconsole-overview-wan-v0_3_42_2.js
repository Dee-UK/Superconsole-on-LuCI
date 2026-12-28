 'use strict';
'require baseclass';
'require status.superconsole-overview-data-v0_3_42_2 as source';
var connectionsOpen=false;
function card(label,value,note){return E('div',{'class':'sc-overview-card'},[E('div',{'class':'sc-overview-label'},label),E('div',{'class':'sc-overview-value'},value),E('div',{'class':'sc-overview-note'},note||'')]);}
return baseclass.extend({title:_('Cellular WAN & public handoff'),load:function(){return source.read();},render:function(data){
 var ct=data.connections,attrs={ontoggle:function(ev){connectionsOpen=ev.target.open;}};if(connectionsOpen)attrs.open='';var connections=ct?E('details',attrs,[E('summary',{},_('Tracked connections')+': '+ct.used+' / '+ct.max),E('div',{'class':'cbi-progressbar',title:ct.used+' / '+ct.max},[E('div',{style:'width:'+Math.min(100,100*ct.used/ct.max)+'%'})]),E('p',{'class':'sc-overview-note'},_('Tracked traffic flows, not devices. Entries can remain briefly after traffic stops. The second number is the tracking capacity.'))]):'';
 var s=data.session||{},h=data.handoff||{},good=s.status==='up'&&h.status==='current';
 if(s.status==='up'&&s.operating_mode==='router')return E('div',{},[
 E('div',{},[E('strong',{},_('Cellular router')),E('span',{'class':'sc-overview-pill'},_('Session up'))]),
 E('div',{'class':'sc-overview-grid'},[
 card(_('Cellular WAN IPv4'),s.address||'—',_('Routed by this device; no public-IP handoff')),
 card(_('Private management'),s.management_address||'—',_('LAN address of this device'))]),
 E('p',{'class':'sc-overview-note'},[_('Modem path: '),s.device||'—',' · ',_('Router mode'),' · ',_('Session is up; Internet reachability has not been tested.')]),
 E('p',{},[E('a',{href:L.url('admin/telephony/cellular')},_('Cellular WAN settings')),' · ',E('a',{href:L.url('admin/superconsole/status')},_('Radio Status'))]),connections]);
 if(!good){var labels={down:_('Cellular session down'),stale:_('Session data is stale'),unavailable:_('Cellular status unavailable')};return E('div',{},[E('strong',{'class':'sc-overview-warn'},labels[s.status]||labels.unavailable),E('p',{},_('Current public-IP handoff cannot be verified. Previous addresses are not shown.'))]);}
 return E('div',{},[
 E('div',{},[E('strong',{},_('Public-IP passthrough')),E('span',{'class':'sc-overview-pill'},_('Session up'))]),
 E('div',{'class':'sc-overview-grid'},[
 card(_('Public IPv4'),h.address,_('Handed to the downstream router')),
 card(_('Gateway'),h.gateway,_('Native cellular handoff')),
 card(_('Private management'),h.management_address||'—',_('Separate from the public lease'))]),
 E('p',{'class':'sc-overview-note'},[_('Modem path: '),s.device||'—',' · ',_('Mode 3'), ' · ',_('Session is up; Internet reachability has not been tested.')]),
 E('p',{},[E('a',{href:L.url('admin/telephony/cellular')},_('Cellular WAN settings')),' · ',E('a',{href:L.url('admin/superconsole/status')},_('Radio Status'))]),connections]);
}});
