'use strict';
'require view';
'require dom';
'require poll';
'require status.superconsole-network-v0_3_42_2 as live';
return view.extend({load:function(){return live.loadInterfaces();},render:function(data){
 var root=E('div'),container=E('div',{},[E('h2',{},_('Network')),root]);dom.content(root,live.interfaces(data));
 poll.add(function(){return live.loadInterfaces().then(function(v){dom.content(root,live.interfaces(v));});},10);
 return container;
},handleSaveApply:null,handleSave:null,handleReset:null});
