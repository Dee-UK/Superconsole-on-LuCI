 'use strict';
'require rpc';
'require baseclass';
var read=rpc.declare({object:'superconsole.overview',method:'get_status',expect:{}}),pending;
return baseclass.extend({read:function(){
 if(!pending)pending=read().catch(function(){return{ok:false,session:{status:'unavailable'},handoff:{status:'unavailable'},lease:{status:'unavailable'}};}).then(function(v){pending=null;return v;});
 return pending;
}});
