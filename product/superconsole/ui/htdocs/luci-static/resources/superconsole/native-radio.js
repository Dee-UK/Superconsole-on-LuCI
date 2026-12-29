'use strict';
// Imported from the heritage luci-app-superconsole (LuCi SuperConsole a64834cb22fc): reads
// superconsole.radio.get_status (contract v3) and gates pages on get_capabilities.
'require baseclass';
'require view';
'require rpc';
'require request';
'require poll';
'require ui';
'require session';
'require superconsole.model as model';

// Contract v3 through core's rpcd plugin: the full envelope (ok, version, provider, value,
// error), which the model validates. Capabilities gate each page.
var getStatus=rpc.declare({object:'superconsole.radio',method:'get_status'});
var getCapabilities=rpc.declare({object:'superconsole.system',method:'get_capabilities'});
function read(){return getStatus().catch(function(){return {ok:false,error:{code:'unavailable'}};});}
function readCapabilities(){return getCapabilities().catch(function(){return null;});}
var PAGE_FEATURE={status:'status',carriers:'carriers'};
function h(tag,attrs){
    var a={},children=[];Object.keys(attrs||{}).forEach(function(k){var v=attrs[k];if(v!=null&&v!==false)a[k.slice(0,2)==='on'?k.slice(2):k]=v;});
    var classes=a.class||'';
    if((tag==='button'||tag==='a')&&classes.indexOf('sc-button')!==-1)classes+=' cbi-button';
    if(tag==='table')classes+=' table cbi-section-table';
    if(['tr','th','td'].includes(tag))classes+=' '+({tr:'tr',th:'th',td:'td'})[tag];
    if(classes)a.class=classes.trim();
    function append(c){if(Array.isArray(c))c.forEach(append);else if(c!=null&&c!==false)children.push(c);}
    Array.prototype.slice.call(arguments,2).forEach(append);return E(tag,a,children);
}
function panel(title,subtitle,body){return h('section',{class:'cbi-section sc-radio-panel'},h('h3',{},title),subtitle?h('p',{class:'cbi-section-descr'},subtitle):null,body);}
function message(text,tone){return h('div',{class:'alert-message '+(tone==='error'?'warning':'notice')},text);}
var stylePending;
function loadStyle(){
    if(!session.getLocalData('superconsole-native-radio-menu-v8')){ui.menu.flushCache();session.setLocalData('superconsole-native-radio-menu-v8',true);}
    // Load before render, then keep the scoped sheet inside #view. Themes may
    // disable or deduplicate head styles while navigating between LuCI views.
    if(!stylePending)stylePending=request.get(L.resource('superconsole/radio-native.css')+'?v='+encodeURIComponent(L.env&&L.env.resource_version||'20261102-radio-ui'),{cache:true,timeout:10000}).then(function(res){
        if(!res.ok||!res.text().trim())throw Error('Radio layout could not be loaded. Refresh to retry.');
        return res.text();
    }).catch(function(error){stylePending=null;throw error;});
    return stylePending;
}
function shown(v,unit){return v==null||v===''?'—':String(v)+(unit?' '+unit:'');}
function keyValue(label,v){return h('div',{class:'sc-radio-kv'},h('small',{},label),h('strong',{},shown(v)));}
function badge(text,active){return h('span',{class:'sc-radio-badge'+(active?' is-active':'')},text);}
function meter(metric,value){var g=model.grade(metric,value);return h('div',{class:'sc-radio-meter tone-'+g.tone,role:'progressbar',title:g.explanation,'aria-label':metric.toUpperCase()+' quality','aria-valuemin':0,'aria-valuemax':100,'aria-valuenow':Math.round(g.percent),'aria-valuetext':shown(value,metric==='rsrp'?'dBm':'dB')+' · '+g.label},h('span',{style:'width:'+g.percent+'%'}));}
function signalCard(r,metric,label,unit){var value=r.primary&&r.primary[metric],g=model.grade(metric,value);return panel(label,null,h('div',{class:'sc-radio-signal tone-'+g.tone},
    h('div',{class:'sc-radio-reading'},shown(value),h('small',{},value==null?'':unit)),meter(metric,value),h('div',{class:'sc-radio-signal-caption'},h('span',{},metric.toUpperCase()),h('strong',{},g.label)),h('p',{class:'cbi-section-descr'},g.explanation)));}
function operatorMark(m){if(!m)return null;/* Heritage T750 r36 marks: the Three logo and the O2 subscript (the accepted product) */return h('div',{class:'sc-radio-operator-stack'},h('div',{class:'sc-radio-operator is-'+m.id,role:'img','aria-label':m.name,title:m.name},m.id==='three'?h('img',{src:L.resource('superconsole/operators/three.svg'),alt:''}):m.id==='vodafone'?h('img',{src:L.resource('superconsole/operators/vodafone.png'),alt:'',error:function(){/* optional mark, installed outside Git until the binary-asset decision */this.replaceWith(document.createTextNode(m.name));}}):m.id==='o2'?['O',h('sub',{},'2')]:m.name),h('small',{class:'sc-radio-mvno'},m.name),m.mvno?h('small',{class:'sc-radio-mvno'},m.mvno):null);}
function trafficIcon(){var ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');svg.setAttribute('viewBox','0 0 16 16');svg.setAttribute('class','sc-radio-traffic-icon');svg.setAttribute('aria-hidden','true');path.setAttribute('d','M2.5 1.5h11a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1h-11a1 1 0 0 1-1-1v-11a1 1 0 0 1 1-1z M3.5 9h2l1.5-4 2 6 1.5-2h2');svg.appendChild(path);return svg;}
function pauseIcon(){var ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');svg.setAttribute('viewBox','0 0 16 16');svg.setAttribute('class','sc-radio-traffic-icon is-pause');svg.setAttribute('aria-hidden','true');path.setAttribute('d','M5 3v10 M11 3v10');svg.appendChild(path);return svg;}
function copied(text){if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(text).catch(function(){});}
function mastTile(mast){if(!mast)return null;var id=String(mast.id!=null?mast.id:mast.enb);return h('a',{class:'sc-radio-band sc-radio-mast',href:mast.url,target:'_blank',rel:'noopener noreferrer',title:(mast.plmn?(mast.kind==='gNB'?'NR':'LTE')+' cell PLMN '+mast.plmn+'. ':'')+'Opens CellMapper and copies '+id+'. Paste it into Tower Search.',onclick:function(){copied(id);}},h('strong',{},id),h('small',{},'Mast '+(mast.kind||'eNB')),mast.network?h('small',{class:'sc-radio-band-state'},'Cell network: '+mast.network):null,h('small',{class:'sc-radio-band-state'},'CellMapper ↗'));}
function scheduledMbps(value) {
    return value > 0 && value < 0.1 ? '<0.1' : Number(value).toFixed(1);
}
function hero(r){return panel('Cellular connection',null,h('div',{},
    h('div',{class:'sc-radio-hero'},h('div',{class:'sc-radio-generation'},r.generation),
        h('div',{class:'sc-radio-hero-copy'},h('h3',{},shown(r.mode)),badge({registered:'Registered',searching:'Searching',denied:'Registration denied',no_service:'No service'}[r.connectionState]||'Unavailable',r.connected)),operatorMark(r.operator),mastTile(r.mast),
        h('div',{class:'sc-radio-bandstrip'},r.carriers.map(function(c){var state=model.carrierState(c);return h('div',{class:'sc-radio-band'+(state.boxActive?' is-active':'')},h('strong',{},shown(c.band)),h('small',{},c.role),h('small',{class:'sc-radio-band-state'},state.traffic?trafficIcon():state.box==='Idle'?pauseIcon():null,state.box));}))),
    r.denialCode==null?null:h('p',{class:'sc-note'},r.denialReason+' (provider code '+r.denialCode+')'),
    h('div',{class:'sc-radio-summary'},r.primary&&r.primary.beam!=null?keyValue('Best SSB beam',String(r.primary.beam)):null,keyValue('Serving band',r.primary&&r.primary.band),keyValue('Serving cell PCI',r.primary&&r.primary.pci),keyValue('Channel',r.primary&&r.primary.channel),keyValue(r.contract===3?'Configured bandwidth':r.contract===2?'Aggregated Bandwidth':'Active reported bandwidth',r.bandwidth),r.contract>=2?keyValue(r.contract===3?'Contributing bandwidth':'Currently scheduled',r.scheduledBandwidth):null,
        r.scheduledDL!=null?keyValue('Scheduled DL',scheduledMbps(r.scheduledDL)+' Mbps'):null,
        r.scheduledUL!=null?keyValue('Scheduled UL',scheduledMbps(r.scheduledUL)+' Mbps'):null)));}
function historyChart(samples,metric){
    var points=samples.filter(function(p){return typeof p[metric]==='number'&&Number.isFinite(p[metric]);}),unit=metric==='ping'?'ms':metric==='rsrp'?'dBm':'dB';
    if(points.length<2)return h('div',{class:'sc-radio-history-empty'},h('strong',{},'Collecting live samples'),h('p',{},'The chart builds from readings in this browser.'));
    var lo=Math.floor(Math.min.apply(null,points.map(function(p){return p[metric];}))-2),hi=Math.ceil(Math.max.apply(null,points.map(function(p){return p[metric];}))+2),end=samples[samples.length-1].time;
    if(metric==='ping')lo=Math.max(0,lo);
    var joined=false,previous=null,d=[];
    samples.forEach(function(p){if(typeof p[metric]!=='number'||!Number.isFinite(p[metric])){joined=false;return;}d.push((joined&&previous!=null&&p.time-previous<=60?'L':'M')+(12+616*(p.time-(end-300))/300).toFixed(1)+','+(136-120*(p[metric]-lo)/(hi-lo)).toFixed(1));joined=true;previous=p.time;});
    var svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 640 152');svg.setAttribute('preserveAspectRatio','none');svg.setAttribute('role','img');svg.setAttribute('aria-label',metric.toUpperCase()+' live history in '+unit);
    [['M12 16H628 M12 76H628 M12 136H628','sc-radio-chart-grid'],[d.join(' '),'sc-radio-chart-line']].forEach(function(p){var path=document.createElementNS(svg.namespaceURI,'path');path.setAttribute('d',p[0]);path.setAttribute('class',p[1]);path.setAttribute('vector-effect','non-scaling-stroke');svg.appendChild(path);});
    var axis=h('div',{class:'sc-radio-history-axis','aria-hidden':'true'},[hi,(hi+lo)/2,lo].map(function(value,i){return h('span',{style:'top:'+((16+i*60)/152*100)+'%'},Math.round(value*10)/10+' '+unit);}));
    return h('div',{},h('div',{class:'sc-radio-history-plot'},axis,svg),h('div',{class:'sc-radio-history-scale'},'5 minutes ago',h('span',{},'Latest sample')));
}
function aggregation(r){return panel('Carrier aggregation',r.contract===3?'Configured carriers · Contributing means scheduling or traffic evidence in the latest sample; a configured carrier without it shows Aggregated, idle':r.contract===2?(r.carriers.length===1?'One serving carrier reported in this sample. Extra carriers may appear during traffic.':'Aggregated carriers · Scheduled means data in the latest sample, so an idle carrier shows Aggregated'):'Active and reported carriers · activity can change while idle',h('div',{},
    h('div',{class:'sc-radio-ca-actions'},h('a',{class:'cbi-button',href:L.url('admin/superconsole/carriers')},'Carrier Detail →')),
    r.carriers.length?r.carriers.map(function(c){var state=model.carrierState(c);return h('div',{class:'sc-radio-ca-row'},h('div',{class:'sc-radio-ca-band'+(state.active?' is-active':'')},shown(c.band)),
        h('div',{},h('strong',{},c.role+' · '+state.label),h('small',{},shown(c.bandwidth,'MHz')+' · PCI '+shown(c.pci)+' · '+shown(c.channel))),
        h('div',{class:'sc-radio-ca-signal'},h('strong',{},shown(c.sinr)),h('small',{},'dB SNR'),c.sinr==null?null:meter('sinr',c.sinr)),
        h('div',{class:'sc-radio-ca-signal'},h('strong',{},shown(c.rsrp)),h('small',{},'dBm RSRP'),c.rsrp==null?null:meter('rsrp',c.rsrp)));}):message('Carrier diagnostics are not reported in this sample.')));}
function status(r,samples,metric,choose,ping){return h('div',{},hero(r),h('div',{class:'sc-radio-signal-grid'},signalCard(r,'rsrp','Signal strength','dBm'),signalCard(r,'rsrq','Signal quality','dB'),signalCard(r,'sinr','Signal to interference','dB')),
    h('div',{class:'sc-radio-lower-grid'},aggregation(r),panel('Signal history','Real samples from this tab · retained between radio pages and reset when the serving cell changes',h('div',{},h('div',{class:'sc-radio-history-controls'},(ping?['rsrp','sinr','ping']:['rsrp','sinr']).map(function(m){return h('button',{type:'button',class:'cbi-button'+(metric===m?' cbi-button-action':''),'aria-pressed':metric===m,onclick:function(){choose(m);}},m==='ping'?'Ping (ms)':m.toUpperCase());})),metric==='ping'?h('p',{class:'sc-radio-ping-status',role:'status'},ping.message):null,historyChart(metric==='ping'?ping.samples:samples,metric)))));}
function metricCell(path,key,kind){return h('td',{},h('strong',{},shown(path[key])),kind?meter(kind,path[key]):null);}
function carrierCard(c){var paths=Array.isArray(c.paths)?c.paths:[],state=model.carrierState(c);return panel(c.role,null,h('div',{},
    h('div',{class:'sc-radio-carrier-head'},h('div',{class:'sc-radio-carrier-band'},shown(c.band)),
        h('div',{class:'sc-radio-carrier-phy'},h('small',{},'Scheduled Mbps'),h('div',{class:'sc-radio-rates'},keyValue('DL',c.mbps_dl==null?null:scheduledMbps(c.mbps_dl)),keyValue('UL',c.mbps_ul==null?null:scheduledMbps(c.mbps_ul)))),
        h('div',{class:'sc-radio-carrier-state'},badge(state.label,state.active))),
    h('div',{class:'sc-radio-carrier-summary'},keyValue('PCI',c.pci),c.beam==null?null:keyValue('Best SSB beam',String(c.beam)),keyValue('Channel',c.channel),keyValue('Bandwidth',shown(c.bandwidth,'MHz')),keyValue('RSRP',shown(c.rsrp,'dBm')),keyValue('RSRQ',shown(c.rsrq,'dB')),keyValue('SNR',shown(c.sinr,'dB'))),
    h('table',{class:'sc-radio-link-table'},h('thead',{},h('tr',{},h('th',{},''),h('th',{},'DL'),h('th',{},'UL'))),h('tbody',{},[['Modulation','mod'],['Layers','layers'],['MCS','mcs']].map(function(p){return h('tr',{},h('th',{scope:'row'},p[0]),h('td',{},shown(c[p[1]+'_dl'])),h('td',{},shown(c[p[1]+'_ul'])));}))),
    h('div',{class:'sc-table-wrap'},h('table',{class:'sc-radio-paths'},h('thead',{},h('tr',{},['Path','RSRP','RSSI','RSRQ','SNR'].map(function(t){return h('th',{},t);}))),h('tbody',{},paths.length?paths.map(function(p){return h('tr',{},h('td',{},'RX'+p.rx),metricCell(p,'rsrp','rsrp'),metricCell(p,'rssi'),metricCell(p,'rsrq','rsrq'),metricCell(p,'snr','sinr'));}):h('tr',{},h('td',{colspan:5},'Per-antenna measurements not reported')))))
    ));}
function carrierDetail(r){return h('div',{},h('p',{class:'cbi-section-descr'},'Live carrier and receive-path measurements. PHY rates describe radio scheduling, not internet throughput. '+(r.contract>=2?'Modulation, layers and MCS can persist from earlier scheduling. ':'')+'RSRP / RSSI: dBm · RSRQ / SNR: dB'),r.carriers.length?h('div',{class:'sc-radio-carrier-grid'},r.carriers.map(carrierCard)):r.connected&&!r.availability.carrier_aggregation?message('Carrier measurements are unavailable. Refresh to retry.','error'):message('No carrier details reported in this sample.'));
}
function telemetryView(page,options){options=options||{};return view.extend({
    load:function(){return Promise.all([read(),loadStyle(),readCapabilities()]);},
    render:function(data){
        var refreshPending=null;
        var cached=session.getLocalData('superconsole-radio-history-v1'),samples=[],cellKey='',metric='rsrp',current=data[0],body=h('div',{}),stamp=h('p',{class:'cbi-section-descr'});
        var pingEnabled=page==='status'&&typeof options.ping==='function',pingSamples=[],pingMessage='Modem → '+(options.pingTarget||'target'),pingPending=false,pingEpoch=0,nextPingAt=0;
        var pingCache=pingEnabled?session.getLocalData('superconsole-radio-ping-v1'):null;
        if(cached&&typeof cached.key==='string'&&Array.isArray(cached.samples)){cellKey=cached.key;samples=cached.samples.slice(-60).filter(function(p){return p&&model.number(p.time)!=null&&(model.number(p.rsrp)!=null||model.number(p.sinr)!=null);});}
        if(pingCache&&pingCache.key===cellKey&&pingCache.target===options.pingTarget&&Array.isArray(pingCache.samples))pingSamples=pingCache.samples.filter(function(p){return p&&Number.isFinite(p.time)&&p.time>=Date.now()/1000-300&&p.time<=Date.now()/1000&&(p.ping===null||Number.isFinite(p.ping)&&p.ping>=0&&p.ping<=3000);}).slice(-60);
        var root=h('div',{class:'sc-radio-native'},h('style',{},data[1]),h('h2',{},page==='carriers'?'Carrier Detail':'Radio Status'),h('div',{class:'cbi-page-actions'},h('button',{type:'button',class:'cbi-button cbi-button-action',onclick:refresh},'Refresh')),body,stamp);
        if(typeof options.extra==='function')root.appendChild(options.extra());
        function draw(record){var r=model.radio({ok:true,value:current});
            if(record){if(!r.connected||r.key!==cellKey){samples=[];cellKey=r.key;pingSamples=[];pingEpoch++;if(pingEnabled)session.setLocalData('superconsole-radio-ping-v1',{key:cellKey,target:options.pingTarget,samples:[]});}
                if(r.connected&&r.primary&&r.observedAt!=null&&!samples.some(function(p){return p.time===r.observedAt;}))samples.push({time:r.observedAt,rsrp:r.primary.rsrp,sinr:r.primary.sinr});
                samples=samples.filter(function(p){return r.observedAt!=null&&p.time>=r.observedAt-300&&p.time<=r.observedAt;}).slice(-60);
                session.setLocalData('superconsole-radio-history-v1',{key:cellKey,samples:samples});
            }
            body.replaceChildren(h('div',{},!r.available?message('Live modem information is unavailable. Refresh to retry.','error'):null,page==='carriers'?carrierDetail(r):status(r,samples,metric,function(m){if(m===metric)return;metric=m;pingEpoch++;draw(false);if(m==='ping')probe();},pingEnabled?{samples:pingSamples,message:pingMessage}:null)));stamp.textContent=r.observedAt!=null?'Sampled '+new Date(r.observedAt*1000).toLocaleTimeString()+' · Live reads do not change modem settings.':'No sample time reported.';
        }
        function pingVisible(){return pingEnabled&&metric==='ping'&&root.isConnected&&document.visibilityState!=='hidden';}
        function probe(){
            if(!pingVisible()||pingPending||Date.now()<nextPingAt)return Promise.resolve();
            var r=model.radio({ok:true,value:current});if(!r.connected){pingMessage='No cellular connection';draw(false);return Promise.resolve();}
            pingPending=true;nextPingAt=Date.now()+10000;var epoch=pingEpoch,key=cellKey;
            return Promise.resolve().then(function(){return options.ping();}).catch(function(){return {available:false,status:'unavailable'};}).then(function(v){
                if(!pingVisible()||epoch!==pingEpoch||key!==cellKey)return;
                var valid=v&&v.available===true&&v.target===options.pingTarget&&typeof v.rtt_ms==='number'&&Number.isFinite(v.rtt_ms)&&v.rtt_ms>=0&&v.rtt_ms<=3000,now=Date.now()/1000;
                pingSamples=pingSamples.filter(function(p){return p.time>=now-300&&p.time<now;});pingSamples.push({time:now,ping:valid?v.rtt_ms:null});pingSamples=pingSamples.slice(-60);
                pingMessage='Modem → '+options.pingTarget+' · '+(valid?v.rtt_ms.toFixed(1)+' ms':v&&(v.status==='timeout'||v.status==='no_reply')?'No reply':'Unavailable');
                session.setLocalData('superconsole-radio-ping-v1',{key:cellKey,target:options.pingTarget,samples:pingSamples});draw(false);
            }).finally(function(){pingPending=false;});
        }
        function refresh(){
            if(!root.isConnected)return Promise.resolve();
            // Manual refresh and LuCI polling must share a read: a slower reply
            // must never overwrite a newer cell or clear its history.
            if(refreshPending)return refreshPending;
            refreshPending=read().then(function(r){if(root.isConnected){current=r;draw(true);}}).finally(function(){refreshPending=null;});
            return refreshPending.then(probe);
        }
        var caps=model.capabilities(data[2]),need=model.feature(caps,PAGE_FEATURE[page]);
        if(need.state!=='supported'){body.replaceChildren(message(need.state==='temporarily_unavailable'?'This information is temporarily unavailable'+(need.reason?' ('+need.reason+')':'')+'. Refresh to retry.':'This device does not offer this information.',need.state==='temporarily_unavailable'?'error':null));return root;}
        draw(true);poll.add(function(){return root.isConnected?refresh():Promise.resolve();},10);return root;
    },handleSaveApply:null,handleSave:null,handleReset:null
});}
return baseclass.extend({h:h,panel:panel,message:message,loadStyle:loadStyle,telemetryView:telemetryView});
