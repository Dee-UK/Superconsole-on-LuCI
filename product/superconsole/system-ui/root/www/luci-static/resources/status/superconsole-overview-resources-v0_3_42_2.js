'use strict';
'require baseclass';
'require status.superconsole-overview-data-v0_3_42_2 as source';
// Keep native system metrics independent of the shared radio model.
'require superconsole.system-metrics as model';
'require superconsole.storage-view as storageView';
var previous=null,history=[],helpOpen=false;
function note(text){return E('p',{'class':'sc-overview-note'},text);}
function metric(value,label){return E('div',{},[E('strong',{'class':'sc-resource-number'},value),E('span',{'class':'sc-overview-note'},' '+label)]);}
function bar(value,label){return E('progress',{max:100,value:value,'aria-label':label,'class':'sc-resource-bar'});}
function card(title,children){return E('section',{'class':'sc-overview-card sc-resource-card'},[E('h4',{},title)].concat(children));}
function details(title,children,open,set){var attrs={ontoggle:function(e){set(e.target.open);}};if(open)attrs.open='';return E('details',attrs,[E('summary',{},title)].concat(children));}
function memoryChart(){
 if(history.length<2)return note('Collecting memory history in this browser…');
 var svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
 svg.setAttribute('viewBox','0 0 400 55');svg.setAttribute('preserveAspectRatio','none');svg.setAttribute('role','img');svg.setAttribute('aria-label','Available memory over five minutes, scale 0 to 100 percent');
 var end=history[history.length-1].time;
 [['M0 3H400 M0 27H400 M0 52H400','sc-resource-gridline'],[history.map(function(s,i){return(i?'L':'M')+(400*(s.time-end+300)/300).toFixed(1)+','+(52-s.percent*.49).toFixed(1);}).join(' '),'sc-resource-line']].forEach(function(item){var p=document.createElementNS(svg.namespaceURI,'path');p.setAttribute('d',item[0]);p.setAttribute('class',item[1]);p.setAttribute('vector-effect','non-scaling-stroke');svg.appendChild(p);});
 return E('div',{'class':'sc-resource-history'},[svg,note('Available RAM · last 5 minutes · this browser')]);
}
return baseclass.extend({title:_('Resources'),load:function(){return source.read();},render:function(reply){
 var data=model.system({ok:true,value:reply&&reply.resources});
 if(!data){previous=null;history=[];return E('p',{'role':'status'},'Resource readings unavailable. Waiting for the next native update.');}
 var memory=model.memorySummary(data.memory),cpu=model.cpuUsage(previous,data.cpu);
 if(!data.cpu||!previous||previous.boot_id!==data.cpu.boot_id||data.cpu.sample_uptime<=previous.sample_uptime||data.cpu.sample_uptime-previous.sample_uptime>120)history=[];
 previous=data.cpu;
 if(memory.available&&data.cpu){var time=data.cpu.sample_uptime;history=history.filter(function(s){return s.time>=time-300&&s.time<time;});history.push({time:time,percent:memory.ratio*100});history=history.slice(-61);}else history=[];
 var ring=E('div',{'class':'sc-resource-ring '+memory.tone,role:'img','aria-label':memory.available?memory.percent+'% memory available':'Memory headroom unknown',style:'--sc-resource-share:'+(memory.available?memory.ratio*100:0)+'%'},[E('div',{},[E('strong',{},memory.available?memory.percent+'%':'—'),E('small',{},'available')])]);
 var mem=card('Memory',[
  E('div',{'class':'sc-resource-memory'},[ring,E('div',{},[E('strong',{},memory.available?memory.label:'Headroom unknown'),note(memory.available?model.bytes(memory.availableBytes)+' available of '+model.bytes(memory.total)+' usable RAM':memory.explanation)])]),
  memoryChart(),details('How to read this',[note('Available memory estimates room for new work without swapping. Linux uses RAM for useful caches; low free RAM alone is not a problem.'),note('Buffered RAM ('+model.bytes(data.memory.buffered)+') is temporary block I/O storage, not a good/bad score. Cached: '+model.bytes(data.memory.cached)+'. These counters overlap.'),note(memory.guide)],helpOpen,function(v){helpOpen=v;})]);
 var cores=(cpu.available?cpu.cores:data.cpu?data.cpu.cores:[]).map(function(c){var pct=cpu.available?c.percent:null;return E('div',{'class':'sc-resource-core'},[E('span',{},'Core '+(c.id+1)),pct==null?E('span',{},'—'):bar(pct,'Core '+(c.id+1)+' busy'),E('strong',{},pct==null?'—':pct.toFixed(1)+'%')]);});
 var activity=card('CPU activity',[metric(cpu.available?cpu.total.toFixed(1)+'%':'—','busy'),note(cpu.available?'Average over '+cpu.interval_seconds+' seconds':data.cpu?'Collecting a second CPU sample…':'CPU measurements unavailable.'),E('div',{},cores),note('Smaller means more spare CPU time. Load average is a task count, not a CPU percentage.')]);
 var storage=card('Storage',[storageView.render(data)]);
 var sensor=data.thermal.find(function(s){return s.id==='soc_max';})||data.thermal[0];
 var trip=sensor&&sensor.trips.filter(function(t){return t.type==='passive';}).sort(function(a,b){return a.celsius-b.celsius;})[0],critical=sensor&&sensor.trips.filter(function(t){return t.type==='critical';}).sort(function(a,b){return a.celsius-b.celsius;})[0];
 var hot=sensor&&critical&&sensor.celsius>=critical.celsius,warm=sensor&&trip&&sensor.celsius>=trip.celsius;
 var temperatures=card('Temperature',[
  E('div',{'class':hot||warm?'sc-overview-warn':''},[metric(sensor?sensor.celsius.toFixed(1)+' °C':'—',sensor?sensor.label:'Temperature')]),
  note(!sensor?'Temperature unavailable.':hot?'At or above the reported critical trip of '+critical.celsius+' °C.':trip?(warm?'At or above':'Below')+' the reported cooling threshold of '+trip.celsius+' °C.':'No cooling threshold reported for this sensor.'),
  E('div',{'class':'sc-resource-sensors'},[E('h5',{},'Board & CPU sensors')].concat(data.thermal.some(function(s){return s!==sensor;})?data.thermal.filter(function(s){return s!==sensor;}).map(function(s){return E('div',{'class':'sc-resource-sensor'},[E('span',{},s.label),E('strong',{},s.celsius.toFixed(1)+' °C')]);}):[note('No additional board or CPU readings reported.')])),note('Native processor and board sensors only. No modem/RF interrogation.')]);
 return E('div',{},[E('div',{'class':'sc-resource-panels'},[mem,activity,storage,temperatures]),note('Live native readings · '+(data.observedAt?new Date(data.observedAt*1000).toLocaleTimeString():'sample time unavailable'))]);
}});
