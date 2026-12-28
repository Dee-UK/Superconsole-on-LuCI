'use strict';
'require view';
'require rpc';
var execute=rpc.declare({object:'file',method:'exec',params:['command','params'],reject:true,timeout:20000});
return view.extend({
 render:function(){
  var busy=false,history=[],at=0,output=E('pre',{'aria-label':'Command output',style:'min-height:16rem;max-height:55vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;'}),input=E('input',{type:'text',class:'cbi-input-text',style:'flex:1;font-family:monospace;',autocomplete:'off',spellcheck:'false','aria-label':'Shell command'}),button=E('button',{type:'button',class:'cbi-button cbi-button-action',click:run},_('Run'));
  function log(text){output.appendChild(document.createTextNode(text+'\n'));output.scrollTop=output.scrollHeight;}
  function run(){var cmd=input.value;if(!L.hasViewPermission()||busy||!cmd.trim())return Promise.resolve();busy=true;button.disabled=true;input.disabled=true;input.value='';history.push(cmd);at=history.length;log('root@modem:~# '+cmd);
   return execute('/usr/libexec/superconsole/diagnostic-run',['15','/bin/sh','-c','cd /root || exit 1\n'+cmd]).then(function(r){log((r.stdout||'')+(r.stderr||''));if(r.code)log(r.code===124?'Time or output limit reached.':'Exit code '+r.code);}).catch(function(e){log('Command result unavailable. Check before trying again.');}).finally(function(){busy=false;button.disabled=false;input.disabled=false;input.focus();});
  }
  input.disabled=button.disabled=!L.hasViewPermission();
  input.addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();run();}else if(e.key==='ArrowUp'){e.preventDefault();at=Math.max(0,at-1);input.value=history[at]||'';}else if(e.key==='ArrowDown'){e.preventDefault();at=Math.min(history.length,at+1);input.value=history[at]||'';}});
  return E('div',{},[E('h2',{},_('Terminal')),E('p',{},_('Administrator shell. Each command starts in /root with a 15-second limit. Use SSH for interactive tools.')),output,E('div',{style:'display:flex;gap:.6rem;align-items:center;'},[E('span',{style:'font-family:monospace;'},'root@modem:~#'),input,button,E('button',{type:'button',class:'cbi-button',click:function(){output.textContent='';}},_('Clear'))])]);
 },handleSaveApply:null,handleSave:null,handleReset:null
});
