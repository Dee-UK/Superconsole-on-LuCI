 'use strict';
'require baseclass';
'require status.superconsole-overview-data-v0_3_42_2 as source';
return baseclass.extend({title:_('Public passthrough lease'),load:function(){return source.read();},render:function(data){
 var lease=data.lease||{},row=lease.record;
 var explanation=_('Read-only carrier handoff. This lease cannot be saved as a private static lease from this status view.');
 if(lease.status!=='current'||!row){if(lease.status==='not_applicable'||(data.session||{}).operating_mode==='router')return E('div',{},[E('strong',{},_('Not in IP passthrough mode')),E('p',{},_('The public-IP handoff lease applies only in IP passthrough. Private LAN leases are listed under DHCP and DNS.'))]);var labels={empty:_('No current lease recorded'),stale:_('Lease data is stale'),down:_('Cellular session down'),unavailable:_('Lease source unavailable')};return E('div',{},[E('strong',{'class':lease.status==='empty'?'':'sc-overview-warn'},labels[lease.status]||labels.unavailable),E('p',{},lease.status==='empty'?_('The native lease source is readable but contains no current downstream-router lease. This does not prove a DHCP failure.'):_('A current lease could not be verified; previous lease details are hidden.')),E('p',{'class':'sc-overview-note'},explanation)]);}
 var remaining=row.expires_at===0?_('Unlimited'):'%t'.format(row.remaining);
 return E('div',{},[E('div',{'class':'sc-overview-table'},[E('table',{'class':'table'},[
 E('tr',{'class':'tr table-titles'},[_('Client'),_('IPv4 address'),_('MAC address'),_('Lease remaining'),_('State')].map(function(t){return E('th',{'class':'th'},t);})),
 E('tr',{'class':'tr'},[row.hostname||_('Downstream router'),row.address,row.mac,remaining,_('Current · read-only')].map(function(t){return E('td',{'class':'td'},t);}))])]),
 E('p',{'class':'sc-overview-note'},explanation),E('p',{'class':'sc-overview-note'},[_('Native DHCP source · sampled '),new Date(data.sampled_at*1000).toLocaleTimeString()])]);
}});
