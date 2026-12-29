'use strict';
'require baseclass';
'require superconsole.model as model';

// Imported from the accepted heritage radio controls (Modes & Locks, Network Scan, CA
// Whitelist), with their layout and wording. Two adaptations for the common product:
// functions are offered from the contract v3 capability document (superconsole.system.
// get_capabilities) instead of a provider action list, and each area is read on its
// own, so that one missing or failing service method marks only its own section as
// unavailable instead of blanking the page. The transport lives in native-controls.js.
var ACTION_FEATURES={config:['bandLock','mode'],cells:['cellLock'],antenna:['antenna'],scan:['scan'],whitelist:['caWhitelist']};
var FEATURE_LABELS={bandLock:'band selection',mode:'radio mode selection',cellLock:'cell locking',antenna:'antenna selection',scan:'network scanning',neighbours:'neighbouring cell lists',caWhitelist:'CA whitelisting'};
function sentence(t){return t.charAt(0).toUpperCase()+t.slice(1);}

function create(o) {
    var h=o.h, panel=o.panel, message=o.message, tag=o.tag, visible=null;
    var s={ loaded:{}, loading:false, error:'', readError:{}, caps:o.capabilities||null, config:null, draft:null, plan:null, cells:[{rat:'lte',band:'',channel:'',pci:''}], remembered:null,
        cell:{slot:''}, lastList:null, antenna:'', antennaUsing:'', antennaSwitches:[], antennaKnown:false, cellMode:'single', multiCells:[], selectedScan:[], scan:{cells:[]}, rat:0, scanBackend:'sdk', seconds:120, whitelist:null, text:'', validation:null, packages:[], selected:'', clear:false, job:null };
    function draw(){o.changed();}
    function call(method,args){return o.request(method,args||{}).then(function(r){if(!r||!r.ok)throw Error(typeof(r&&r.error)==='string'?r.error:r&&r.error&&(r.error.message||r.error.code)||'Radio operation unavailable');return r.value;});}
    function fail(e){s.error=e.message||String(e);draw();}
    function action(fn){if(s.loading)return;s.loading=true;s.error='';draw();Promise.resolve().then(fn).catch(fail).finally(function(){s.loading=false;draw();});}
    function button(text,fn,disabled){return h('button',{type:'button',class:'sc-button',disabled:disabled||s.loading,onclick:fn},text);}
    function has(feature){return model.supported(s.caps,feature);}
    function can(action){if(action==='cells_multi'){var f=model.feature(s.caps,'cellLock');return f.state==='supported'&&typeof f.max_slots==='number'&&f.max_slots>1;}return (ACTION_FEATURES[action]||[]).some(has);}
    // Why a function is not offered: a temporary reason from the device, or not offered at all.
    function notOffered(features){
        var busy=features.map(function(f){return [f,model.feature(s.caps,f)];}).filter(function(x){return x[1].state==='temporarily_unavailable';});
        var pending=busy.filter(function(x){return x[1].reason==='integration_pending';});
        if(pending.length&&pending.length===busy.length)return message(pending.map(function(x){return sentence(FEATURE_LABELS[x[0]])+' is not yet integrated for this device in this release';}).join('. ')+'.');
        if(busy.length)return message(busy.map(function(x){return sentence(FEATURE_LABELS[x[0]])+' is temporarily unavailable'+(x[1].reason?' ('+x[1].reason+')':'');}).join('. ')+'. Refresh to retry.','error');
        return message('This device does not offer '+features.map(function(f){return FEATURE_LABELS[f];}).join(' or ')+'.');
    }
    function part(area,p){return p.catch(function(e){s.readError[area]=e.message||String(e);return null;});}
    function load(page){s.loaded[page]=true;return call('get_state',{area:'job'}).catch(function(){return null;}).then(function(job){s.job=job;return reload(page);});}
    function reload(page){
        s.readError={};
        if(page==='options')return Promise.all([can('config')?part('config',call('get_config')):null,can('cells')?part('cells',call('get_state',{area:'cells'})):null]).then(function(v){
            var c=v[0]?model.controlConfig(v[0]):null;s.config=c;s.draft=c?{mode:c.mode,expected_hex:c.expected_hex,expected_mode:c.expected_mode,expected_revision:c.expected_revision}:null;if(c)c.groups.forEach(function(g){s.draft[g.id]=g.allowed.slice();});
            s.slots=v[1]&&Array.isArray(v[1].slots)?v[1].slots:null;s.lastList=v[1]&&v[1].last_list||null;s.remembered=v[1]&&!s.slots?v[1].state:null;s.plan=null;if(s.slots&&!s.slots.some(function(x){return x.id===s.cell.slot;})){var m=s.cell.rat&&s.slots.find(function(x){return x.rat===s.cell.rat;});s.cell.slot=(m||s.slots[0]).id;}
            return can('antenna')?part('antenna',call('get_state',{area:'antenna'}).then(function(a){s.antenna=a.mode;s.antennaUsing=a.selected||a.using||'';s.antennaKnown=!!a.selected;s.antennaSwitches=a.switches||[];})):null;});
        if(page==='scan')return Promise.all([can('scan')?part('scan',call('get_state',{area:'scan'})):null,has('neighbours')?part('neighbours',call('get_state',{area:'neighbours'})):null]).then(function(v){s.scan=v[0]||{cells:[]};s.neighbours=v[1]&&v[1].cells||[];s.selectedScan=[];});
        if(!can('whitelist'))return Promise.resolve();
        return part('whitelist',Promise.all([call('get_state',{area:'whitelist'}),call('get_state',{area:'packages'})])).then(function(v){s.whitelist=v?v[0]:null;s.packages=v&&v[1]&&v[1].packages||[];if(!s.selected&&s.packages.length)s.selected=s.packages[0].name;}).then(readEnforcement);
    }
    // Read the modem's saved list and switch separately from any editor draft.
    var enforcement=model.feature(s.caps,'caWhitelist');
    function offersEnforcement(){
        return can('whitelist') && Array.isArray(enforcement.kinds) && (enforcement.kinds.includes('endc-enforcement') || enforcement.kinds.includes('endc-lte-check'));
    }
    function readEnforcement(){
        if(!offersEnforcement())return;
        s.endc=null;
        return part('endc',call('validate_whitelist',{data:{native:'endc_enforcement'}})).then(function(v){
            if(v && (typeof v.enabled==='boolean' || typeof v.lte_check==='boolean'))s.endc=v;
        });
    }
    function enforcementPanel(){
        if(!offersEnforcement())return null;
        var title='EN-DC whitelist', v=s.endc, busy=!!(s.job&&!s.job.done);
        if(!v)return panel(title,'LTE + 5G NSA',message(busy && s.job.kind==='wl_endc'?'Waiting for the radio…':s.loading?'Reading the modem…':'Switch state unavailable. Refresh to retry.'));
        var known=Number.isInteger(v.entries) && v.entries>=0, ready=v.enabled || (known && v.entries>0);
        var writable=L.hasViewPermission() && ['classified','unrestricted'].includes(enforcement.write);
        var count=known?v.entries+' stored '+(v.entries===1?'entry':'entries'):'Stored list unavailable';
        function setting(key,name,number,allowed,warning){
            var current=v[key], label=number?name+' · '+number:name;
            if(typeof current!=='boolean')return h('p',{},label+' · Unavailable');
            var disabled=!allowed || !writable || s.loading || busy || !/^[0-9a-f]{64}$/.test(v.revision||'');
            function change(event){
                // Keep the last readback visible until the confirmed job completes.
                event.target.checked=current;
                if(disabled || s.endc!==v || s.loading || (s.job&&!s.job.done))return;
                var data={revision:v.revision};
                data[key]=!current;
                submit('wl_endc',data,(current?'Disable ':'Enable ')+label+' and restart the radio? '+
                    'Cellular service will disconnect briefly. '+warning+' Saved lists stay unchanged.');
            }
            return h('label',{class:'sc-at-slider'},
                h('input',{type:'checkbox',role:'switch','aria-label':label,checked:current,disabled:disabled,onchange:change}),
                h('span',{class:'sc-at-switch-track','aria-hidden':'true'}),
                h('strong',{},name+' · '+(current?'On':'Off')),number?h('span',{class:'sc-note'},'Feature '+number):null);
        }
        var lists=typeof v.enabled==='boolean', check=typeof v.lte_check==='boolean' && enforcement.kinds.includes('endc-lte-check');
        return panel(lists?title:'EN-DC reporting',lists?'LTE + 5G NSA · '+count:'LTE + 5G NSA',h('div',{},
            check?setting('lte_check','Require LTE CA match',null,true,
                'When on, the LTE bands in an EN-DC combination must also be reported together for LTE alone.'):null,
            check?h('p',{class:'sc-note'},'Off allows 4G + 5G combinations even when the 4G combination is missing from the LTE report.'):null,
            lists?h('div',{},
            setting('enabled','Whitelist enforcement',990,ready,
                'This may also affect blacklist and NR SA filtering. Fallback matching stays unchanged.'),
            !ready?message('A readable, non-empty EN-DC whitelist is needed to enable enforcement.'):null,
            setting('fallback','Fallback matching',1353,enforcement.kinds.includes('endc-fallback'),
                'This changes how combinations can match the stored list. Whitelist enforcement stays unchanged.'),
            h('p',{class:'sc-note'},'Fallback matching may allow subsets of stored combinations. Each confirmed change restarts the radio. Unsaved edits are ignored.')):null,
            writable?null:message('Read-only access.')));
    }
    function submit(kind,data,prompt,stateHash){
        if(prompt&&!window.confirm(prompt))return;
        if(kind==='wl_endc')s.endc=null;
        var args={kind:kind,data:data||{},confirmed:true};if(stateHash)args.state_hash=stateHash;
        action(function(){return call('submit',args).then(function(job){s.job=job;s.plan=null;if(['wl_endc','antenna'].includes(kind)&&(!job||job.done))return reload(visible);});});
    }
    function review(kind,data){action(function(){return call('plan_config',{kind:kind,data:data||{}}).then(function(p){s.plan=Object.assign({},p,{data:data||{}});});});}
    function reviewed(kinds){var p=s.plan;if(!p||!p.state_hash||!kinds.includes(p.kind))return null;
        return h('div',{class:'sc-message'},h('strong',{},'Ready to apply'),(p.summary||[]).map(function(t){return h('p',{},t);}),p.disrupts?h('p',{},'Cellular service and access to this page may briefly drop.'):null,
            button('Apply',function(){submit(p.kind,p.data,p.kind==='antenna'?'Apply this antenna mode to LTE and NR? Service may briefly drop.':'Apply this change?',p.state_hash);}),button('Cancel',function(){s.plan=null;draw();}));}
    function summary(){
        var j=s.job;if(!j||!j.id)return null;
        if(visible==='scan'&&j.kind!=='scan'||visible==='options'&&!['config','restore_config','cells','cell_list','antenna','reboot'].includes(j.kind)||visible==='whitelist'&&j.kind.indexOf('wl_')!==0&&j.kind!=='reboot')return null;
        var result=j.result&&j.result.value||j.result;
        var labels={config:'Bands & mode',restore_config:'Restore bands & mode',cells:'Cell lock',cell_list:'Multi-cell lock',antenna:'Antenna',reboot:'Restart',scan:'Network scan',wl_endc:'EN-DC whitelist settings',wl_build:'Build whitelist package',wl_clear_build:'Build clear package',wl_preview:'Installation preview',wl_deploy:'Install whitelist package'};
        var report=result&&result.result||result||{}, detail='The operation finished successfully.';
        if(j.kind==='config'||j.kind==='restore_config')detail=report.verified?'Modem settings read back and verified.':'Settings submitted. Refresh to check the current configuration.';
        else if(j.kind==='scan')detail=(report.cells||[]).length+' cell records saved. Connection recovery: '+(report.recovery||'not reported')+'.';
        else if(j.kind==='wl_build'||j.kind==='wl_clear_build')detail=(report.combo_count||0)+' combinations packaged. Nothing has been installed or activated.';
        else if(j.kind==='wl_preview')detail='Installation preview completed. Nothing has been installed or activated.';
        else if(j.kind==='wl_deploy')detail='Package installed. Activation and running-list verification are still required.';
        else if(j.kind==='cells')detail='Cell lock request accepted. Full lock-list readback is unavailable.';
        var outcome=model.jobReport(j);
        // A finished install stays the latest job after the restart that applies it. Once the
        // modem runs the installed package (applied) or the clear list (cleared), say so.
        var wl=j.kind==='wl_deploy'&&j.done&&s.whitelist&&s.whitelist.state,running=!!(wl&&(wl.applied||wl.cleared));
        if(running&&outcome)outcome={heading:wl.applied?'Installed and running':'Clear list running',ok:true,detail:wl.applied?'The modem is running the installed package ('+wl.running_combos+' combinations).':'The modem is using its own combinations.'};
        return panel(outcome?outcome.heading:j.done?(j.ok?'Operation completed':'Operation needs attention'):'Operation running',labels[j.kind]||'Radio operation',h('div',{},
            j.error?message(j.error,'error'):null,
            outcome?h('p',{class:'sc-note'},outcome.detail):j.done?h('p',{class:'sc-note'},j.ok?detail:'The operation did not complete. Refresh to check the current state before retrying.'):h('p',{class:'sc-note'},'Progress survives a page refresh. Do not repeat a change while it is running.'),
            j.kind==='wl_deploy'&&j.done&&j.ok&&!running?h('p',{class:'sc-note'},'Package staged. Reboot through ',h('a',{href:L.url('admin/system/reboot')},'LuCI System → Reboot'),', then refresh Whitelisting to verify the running list.'):null));
    }
    function locks(){
        var c=s.config,d=s.draft;
        var write=can('config');
        var bandControls=!can('config')?notOffered(['bandLock','mode']):s.readError.config?message(s.readError.config,'error'):!c||!d?message(s.loading?'Reading modem configuration…':'Band configuration unavailable. Use Refresh to retry.'):h('div',{},
            !write?message('Shown as the modem reports them. Changing bands and mode is not available on this modem yet.'):!c.writeEnabled?message('Band/mode reads and review are available. Applying changes is temporarily disabled pending readback verification.'):null,
            h('label',{class:'sc-control-label'},'Radio mode',h('select',{value:d.mode,disabled:!write||c.modeWritable===false,onchange:function(e){d.mode=c.numericModes?Number(e.target.value):e.target.value;s.plan=null;draw();}},!d.mode?h('option',{value:'',selected:true,disabled:true},'Current setting differs from these modes'):null,c.modes.map(function(m){return h('option',{value:m.id,selected:m.id===d.mode},m.label);}))),
            h('div',{class:'sc-band-groups'},c.groups.map(function(g){return h('div',{class:'sc-band-picker',role:'group','aria-label':g.title+' bands'},h('strong',{},g.title),
                h('div',{class:'sc-band-checks'},g.supported.map(function(n){return h('label',{class:d[g.id].includes(n)?'is-selected':''},h('input',{type:'checkbox',disabled:!write||g.writable===false,checked:d[g.id].includes(n),onchange:function(e){d[g.id]=e.target.checked?d[g.id].concat(n):d[g.id].filter(function(v){return v!==n;});s.plan=null;draw();}}),g.prefix+n);})),
                write&&g.writable!==false?button('Select all',function(){d[g.id]=g.supported.slice();s.plan=null;draw();}):null);})),
            !write?null:h('div',{class:'sc-control-actions'},button('Review changes',function(){if(!c.directPlan)return review('config',d);action(function(){return call('plan_config',{data:d}).then(function(p){s.plan=p;});});}),
                button('Restore previous bands & mode',function(){if(!c.directPlan)return review('restore_config');submit('restore_config',{},'Restore the previous bands and radio mode? Cellular service may reconnect.');},!c.canRestore)),
            reviewed(['config','restore_config']),s.plan&&!s.plan.state_hash?h('div',{class:'sc-message'},h('strong',{},'Ready to apply'),h('p',{},'LTE: '+s.plan.lte.map(function(n){return 'B'+n;}).join(', ')+' · NR: '+s.plan.nr.map(function(n){return 'N'+n;}).join(', ')),
                button('Apply bands & mode',function(){submit('config',d,'Apply the reviewed bands and radio mode? Cellular service and access to this page may briefly drop.');},!c.writeEnabled)):null);
        var multi=s.cellMode==='multi',activeCells=multi?s.multiCells:s.cells;
        var cellRows=activeCells.map(function(c,index){return h('tr',{},
            h('td',{class:'sc-lock-rat'},h('select',{'aria-label':'Cell '+(index+1)+' RAT',onchange:function(e){c.rat=e.target.value;}},h('option',{value:'lte',selected:c.rat==='lte'},'LTE'),h('option',{value:'nr',selected:c.rat==='nr'},'NR'))),
            ['band','channel','pci'].map(function(k){return h('td',{},h('input',{type:'text',value:c[k],'aria-label':'Cell '+(index+1)+' '+k,placeholder:k==='pci'?'Any':k==='channel'?'ARFCN':'Band',oninput:function(e){c[k]=e.target.value;}}));}),
            h('td',{class:'sc-lock-remove'},multi?h('button',{type:'button',class:'sc-button','aria-label':'Remove cell '+(index+1),onclick:function(){s.multiCells.splice(index,1);draw();}},'×'):null));
        });
        var slotLock=s.slots&&s.slots.find(function(x){return x.id===s.cell.slot;}),multiLock=s.cellMode==='multi'&&can('cells_multi');
        if(multiLock&&!s.multiCells.length)s.multiCells.push({rat:'lte',channel:'',pci:'',band:''});
        function field(k,label){return h('label',{},label,h('input',{type:'text',value:s.cell[k]||'','aria-label':label,oninput:function(e){s.cell[k]=e.target.value;s.plan=null;}}));}
        var cellPane=s.slots?panel('Cell locks',multiLock?'Up to 64 cells per radio':'What the modem reports, compared with the serving cell',h('div',{},
            can('cells')?h('div',{class:'sc-lock-modes',role:'group','aria-label':'Cell lock type'},['single','multi'].map(function(mode){var on=multiLock===(mode==='multi');return h('button',{type:'button',class:'sc-button'+(on?' is-active':''),'aria-pressed':on,disabled:mode==='multi'&&!can('cells_multi'),title:mode==='multi'&&!can('cells_multi')?'Multi-cell locks are not enabled on this modem.':null,onclick:function(){s.cellMode=mode;s.plan=null;draw();}},mode==='multi'?'Multi-cell lock':'Single-cell lock');})):null,
            can('cells')?message(multiLock?'Replaces the native LTE/NR list. The modem may accept only part of it, and a saved request is not a live readback. A multi-cell lock lasts until the modem restarts.':'A single-cell lock stays in place after a restart. Applying a lock restarts the radio.'):null,
            multiLock?null:h('div',{class:'sc-table-wrap'},h('table',{},h('thead',{},h('tr',{},['Lock','State','Requested'].concat(can('cells')?['']:[]).map(function(x){return h('th',{},x);}))),
                h('tbody',{},s.slots.map(function(l){var r=l.requested;return h('tr',{},h('td',{},l.label),h('td',{class:'sc-lock-state'},model.lockLabel(l.state)),h('td',{},r?[r.band,'channel '+r.channel,'PCI '+r.pci].filter(Boolean).join(' · '):'—'),
                    can('cells')?h('td',{class:'sc-lock-remove'},l.state==='none'?null:button('Remove',function(){review('cells',{slot:l.id,clear:true});})):null);})))),
            can('cells')&&multiLock?h('div',{},
                s.lastList?h('p',{class:'sc-note'},'Last '+(s.lastList.cleared?'clear':'request')+' · '+new Date(s.lastList.applied*1000).toLocaleString()+': '+s.lastList.summary+' (request history, not live readback)'):h('p',{class:'sc-note'},'No multi-cell request is saved. This does not prove that no list is set.'),
                s.multiCells.map(function(c,i){function edit(k,label){return h('label',{},label,h('input',{type:'text',value:c[k]||'','aria-label':label+' '+(i+1),placeholder:k==='pci'?'any':'',oninput:function(e){c[k]=e.target.value;s.plan=null;}}));}
                    return h('div',{class:'sc-lock-add'},h('label',{},'Network',h('select',{'aria-label':'Network '+(i+1),onchange:function(e){c.rat=e.target.value;if(c.rat!=='nr')c.band='';s.plan=null;draw();}},[['lte','4G LTE'],['nr','5G NR']].map(function(x){return h('option',{value:x[0],selected:c.rat===x[0]},x[1]);}))),
                        edit('channel',c.rat==='nr'?'ARFCN':'EARFCN'),edit('pci','PCI'),c.rat==='nr'?edit('band','Band'):null,button('Remove',function(){s.multiCells.splice(i,1);s.plan=null;draw();}));}),
                h('div',{class:'sc-control-actions'},button('Add cell',function(){s.multiCells.push({rat:'lte',channel:'',pci:'',band:''});s.plan=null;draw();}),
                    button('Apply multi-cell lock',function(){
                        var cells=s.multiCells.filter(function(c){return String(c.channel).trim();}).map(function(c){
                            var cell={rat:c.rat,channel:c.channel,pci:c.pci||'any'};
                            if(c.rat==='nr')cell.band=c.band;
                            return cell;
                        });
                        review('cell_list',{cells:cells});
                    }),
                    button('Clear multi-cell lock',function(){review('cell_list',{clear:true});})),
                reviewed(['cell_list'])):null,
            can('cells')&&!multiLock?h('div',{class:'sc-lock-add'},h('label',{},'Lock',h('select',{'aria-label':'Lock',onchange:function(e){s.cell.slot=e.target.value;s.plan=null;draw();}},s.slots.map(function(l){return h('option',{value:l.id,selected:l.id===s.cell.slot},l.label);}))),
                field('pci','PCI'),field('channel','Channel'),slotLock&&slotLock.needs_band?field('band','Band'):null,slotLock&&slotLock.needs_scs?field('scs','SCS (kHz)'):null,
                button('Add Lock',function(){var r=Object.assign({},s.cell);delete r.rat;review('cells',r);}),button('Clear all locks',function(){review('cells',{clear:true});})):null,
            reviewed(['cells']))):null;
        var antennaWrite=L.hasViewPermission() && ['classified','unrestricted'].includes(model.feature(s.caps,'antenna').write);
        var antenna=can('antenna')?panel('Modem Antenna',null,h('div',{},
            h('label',{class:'sc-control-label'},'Antenna',h('select',{'aria-label':'Antenna',disabled:!antennaWrite||s.loading||!!(s.job&&!s.job.done),onchange:function(e){
                if(!antennaWrite||s.loading||(s.job&&!s.job.done))return;
                var mode=e.target.value;s.plan=null;
                if(mode===s.antenna){draw();return;}
                review('antenna',{mode:mode});
            }},['auto','directional','wide','omni'].map(function(m){return h('option',{value:m,selected:m===s.antenna},m==='auto'?'Automatic':sentence(m));}))),
            s.antenna==='auto'?h('p',{class:'sc-note'},'Currently using: '+(s.antennaUsing||'not reported yet')):null,s.antennaSwitches.length&&!s.antennaKnown?h('p',{class:'sc-note'},'Switch positions: '+s.antennaSwitches.join(' · ')):null,reviewed(['antenna']))):null;
        var cellNotice=!can('cells')?panel('Cell locks',null,notOffered(['cellLock'])):s.readError.cells?panel('Cell locks',null,message(s.readError.cells,'error')):null;
        if(antenna&&s.readError.antenna)antenna=panel('Modem Antenna',null,message(s.readError.antenna,'error'));
        return h('div',{},panel('Bands & mode','Radio mode and allowed bands',bandControls),cellNotice,cellPane,antenna,
            !can('cells')||s.slots||s.readError.cells?null:panel('Native cell lock','Single-cell, which persists, or multi-cell, which does not',h('div',{},
                h('div',{class:'sc-lock-modes',role:'group','aria-label':'Cell lock type'},['single','multi'].map(function(mode){return h('button',{type:'button',class:'sc-button'+(s.cellMode===mode?' is-active':''),'aria-pressed':s.cellMode===mode,onclick:function(){s.cellMode=mode;draw();}},mode==='single'?'Single-cell lock':'Multi-cell lock');})),
                message(multi?'A multi-cell lock lasts until the modem restarts.':'A single-cell lock stays in place after a restart.'),
                message('Applying a lock can interrupt service. This console remembers the accepted request; the SDK does not provide a readback of the complete lock list.'),
                s.remembered?h('p',{class:'sc-note'},'Last request: '+(s.remembered.summary||JSON.stringify(s.remembered))):h('p',{class:'sc-note'},'No native lock is recorded by this console. This does not prove that the modem is unlocked.'),
                multi?h('p',{class:'sc-note'},activeCells.length+' of 32 cells · Add rows here or select cells from Scan. Applying replaces the current lock list.'):null,
                h('div',{class:'sc-table-wrap'},h('table',{class:'sc-cell-lock-table'},h('colgroup',{},['sc-lock-rat-col','sc-lock-band-col','sc-lock-channel-col','sc-lock-pci-col','sc-lock-remove-col'].map(function(cl){return h('col',{class:cl});})),h('thead',{},h('tr',{},['RAT','Band','Channel','PCI',''].map(function(v){return h('th',{},v);}))),h('tbody',{},cellRows.length?cellRows:h('tr',{},h('td',{colspan:5},'Add a cell to start your multi-cell list.'))))),
                h('div',{class:'sc-control-actions'},multi?button('Add cell',function(){s.multiCells.push({rat:'lte',band:'',channel:'',pci:''});draw();},s.multiCells.length>=32):null,
                    button(multi?'Apply multi-cell lock':'Apply cell lock',function(){submit('cells',{clear:false,cells:activeCells},'Apply this '+(multi?'multi-cell':'single-cell')+' lock? This replaces the current lock list. Service may reconnect.');},!activeCells.length),
                    button('Clear cell lock',function(){submit('cells',{clear:true,cells:[]},'Clear the native cell lock list and return to automatic cell selection? Bands and mode are unchanged.');})))));
    }
    function exported(format){var cells=Array.isArray(s.scan.cells)?s.scan.cells:[];var text=format==='json'?JSON.stringify(s.scan,null,2):[['RAT','Band','ARFCN','PCI','PLMN','Cell ID','RSRP','RSRQ','SNR']].concat(cells.map(function(c){return[c.rat,c.band,c.arfcn,c.pci,c.plmn,c.cell_id,c.rsrp,c.rsrq,c.snr];})).map(function(row){return row.map(function(v){return '"'+String(v==null?'':v).replace(/"/g,'""')+'"';}).join(',');}).join('\n');return h('a',{class:'sc-button',download:'network-scan.'+format,href:'data:'+(format==='json'?'application/json':'text/csv')+';charset=utf-8,'+encodeURIComponent(text)},'Export '+format.toUpperCase());}
    function scanKey(c){return [c.plmn,c.rat,c.band,c.arfcn,c.pci,c.cell_id].join(':');}
    function selectedCells(){return (s.scan.cells||[]).filter(function(c){return s.selectedScan.includes(scanKey(c));});}
    function useSelected(multi){
        var picked=selectedCells().map(function(c){return {rat:c.rat==='NR'?'nr':'lte',band:String(c.band),channel:String(c.arfcn),pci:String(c.pci)};});
        if(!picked.length)return;
        if(has('neighbours')&&multi){picked.forEach(function(c){var cell={rat:c.rat,channel:c.channel,pci:c.pci,band:c.rat==='nr'?c.band:''};if(!s.multiCells.some(function(v){return v.rat===cell.rat&&v.channel===cell.channel&&v.pci===cell.pci;}))s.multiCells.push(cell);});s.cellMode='multi';s.selectedScan=[];o.go('options');draw();return;}
        if(has('neighbours')){var c=picked[0];s.cell={slot:c.rat==='nr'?'nr_nsa':'lte',pci:c.pci,channel:c.channel,band:c.band};s.selectedScan=[];o.go('options');draw();return;}
        if(multi){var list=s.multiCells.slice();picked.forEach(function(c){if(!list.some(function(v){return v.rat===c.rat&&v.band===c.band&&v.channel===c.channel&&v.pci===c.pci;}))list.push(c);});
            if(list.length>32){fail(Error('A multi-cell lock supports up to 32 cells. Remove some selections or draft rows.'));return;}s.multiCells=list;
        }else{if(picked.length!==1)return;s.cells=picked;s.cell={slot:'',rat:picked[0].rat,pci:picked[0].pci,channel:picked[0].channel,band:picked[0].band};}
        s.cellMode=multi?'multi':'single';s.selectedScan=[];o.go('options');draw();
    }
    function scanGroups(cells){
        var groups=Object.create(null);cells.forEach(function(c){var plmn=String(c.plmn||'Unknown PLMN'),rat=c.rat||'Unknown RAT';
            if(!groups[plmn])groups[plmn]={operator:c.operator||'',rats:Object.create(null),count:0};
            var g=groups[plmn];if(!g.rats[rat])g.rats[rat]=[];g.rats[rat].push(c);g.count++;
        });
        return Object.keys(groups).sort().map(function(plmn){var g=groups[plmn];return h('details',{class:'sc-scan-plmn',open:true},
            h('summary',{},h('strong',{},g.operator||plmn),g.operator?h('span',{},'('+plmn+')'):null),
            Object.keys(g.rats).sort().map(function(rat){return h('section',{class:'sc-scan-rat','aria-label':plmn+' '+rat},
                h('h3',{},(rat==='NR'?'5G NR':rat)+' · '+g.rats[rat].length+' cells'),
                h('div',{class:'sc-table-wrap'},h('table',{class:'sc-scan-table'},h('thead',{},h('tr',{},['','Band','Channel','PCI',rat==='NR'?'Mast (gNB, derived)':'Mast (eNodeB)','Cell','RSRP (dBm)','RSRQ (dB)','SNR (dB)'].map(function(x){return h('th',{},x);}))),
                    h('tbody',{},model.scanOrder(g.rats[rat]).map(function(c){var key=scanKey(c);return h('tr',{},
                        h('td',{},h('input',{type:'checkbox',checked:s.selectedScan.includes(key),'aria-label':'Select '+plmn+' '+rat+' channel '+c.arfcn+' PCI '+c.pci,onchange:function(e){s.selectedScan=e.target.checked?s.selectedScan.concat(key):s.selectedScan.filter(function(v){return v!==key;});draw();}})),
                        model.scanRow(c).map(function(x){return h('td',{},x==null?'—':x);}));})))));
            }));});
    }
    // A modem that reports networks rather than cells (an operator search): one row each.
    function networks(list){if(!Array.isArray(list)||!list.length)return null;var status={current:'In use',available:'Available',forbidden:'Forbidden',unknown:'Unknown'};
        return h('div',{},h('p',{class:'sc-note'},'This modem reports the networks it can see, not individual cells.'),h('div',{class:'sc-table-wrap'},h('table',{class:'sc-scan-table'},
            h('thead',{},h('tr',{},['Network','PLMN','Radio','Status'].map(function(x){return h('th',{},x);}))),
            h('tbody',{},list.map(function(n){return h('tr',{},[n.operator||n.plmn,n.plmn,n.rat==='NR'?'5G NR':n.rat,status[n.status]||n.status].map(function(x){return h('td',{},x==null?'—':String(x));}));})))));}
    function neighbours(){var rows=s.neighbours||[];return panel('Neighbouring cells','What the modem lists without scanning · PCI and channel only',s.readError.neighbours?message(s.readError.neighbours,'error'):rows.length?h('div',{class:'sc-table-wrap'},h('table',{},h('thead',{},h('tr',{},['RAT','Band','Channel','PCI',''].map(function(x){return h('th',{},x);}))),
        h('tbody',{},rows.map(function(c){return h('tr',{},[c.rat,c.band,c.channel,c.pci,c.serving?'Serving':''].map(function(x){return h('td',{},x==null||x===''?'—':x);}));})))):message('The modem lists no neighbouring cells.'));}
    function scan(){if(!can('scan'))return h('div',{},panel('Network Scan',null,notOffered(['scan'])),has('neighbours')?neighbours():null);
        var kinds=model.feature(s.caps,'scan').kinds,accumulator=Array.isArray(kinds)&&kinds.indexOf('accumulate')!==-1;
        if(!accumulator)s.scanBackend='sdk';
        var v=s.scan||{},cells=Array.isArray(v.cells)?v.cells:[],selected=selectedCells().length;return panel('Network Scan',accumulator?'Standard or accumulator scan':'Standard scan',h('div',{},
        message('A scan can interrupt cellular data. Start only when another internet connection is available. Stop requests retain partial results and run the existing recovery checks.'),
        h('div',{class:'sc-control-actions'},accumulator?h('label',{},'Scan mode ',h('select',{'aria-label':'Scan mode',onchange:function(e){s.scanBackend=e.target.value;draw();}},[['sdk','Standard'],['accumulate','Accumulator']].map(function(x){return h('option',{value:x[0],selected:s.scanBackend===x[0]},x[1]);}))):null,
            h('label',{},'Radio ',h('select',{'aria-label':'Scan radio',onchange:function(e){s.rat=Number(e.target.value);}},[[0,'LTE + NR'],[2,'LTE'],[1,'NR']].map(function(x){return h('option',{value:x[0],selected:s.rat===x[0]},x[1]);}))),
            h('label',{},'Time limit ',h('select',{onchange:function(e){s.seconds=Number(e.target.value);}},[[60,'1 minute'],[120,'2 minutes'],[300,'5 minutes'],[600,'10 minutes']].map(function(x){return h('option',{value:x[0],selected:s.seconds===x[0]},x[1]);}))),
            button('Start scan',function(){submit('scan',{rat:s.rat,seconds:s.seconds,backend:s.scanBackend},'Start '+(s.scanBackend==='accumulate'?'an accumulator':'a standard')+' modem network scan? The cellular connection may drop while the scan runs.');},!!(s.job&&!s.job.done)),
            button('Stop scan',function(){action(function(){return call('cancel_scan');});},!v.running)),
        s.scanBackend==='accumulate'?h('p',{class:'sc-note'},'Repeats short native scans within the selected budget, merging cells and PLMNs and retaining their strongest RSRP. LTE + NR alternates radio types. Stop keeps partial results; recovery and cancellation can add time. Each run starts a new collection.'):null,
        h('p',{class:'sc-note'},v.message||'Ready to scan.'),h('p',{class:'sc-note'},[v.backend==='accumulate'?'Accumulator':v.backend==='sdk'?'Standard':null,v.phase,v.outcome,v.recovery].filter(Boolean).join(' · ')),
        h('div',{class:'sc-control-actions'},exported('json'),exported('csv')),
        h('div',{class:'sc-scan-selection'},h('span',{},selected+' selected'),
            button('Use for single-cell lock',function(){useSelected(false);},selected!==1),
            has('neighbours')&&!can('cells_multi')?null:button('Add to multi-cell lock',function(){useSelected(true);},!selected)),
        h('p',{class:'sc-note'},'Results grouped by PLMN, then radio type. RSRP in dBm; RSRQ and SNR in dB. Selecting cells only prepares a lock draft.'),
        s.readError.scan?message(s.readError.scan,'error'):cells.length?scanGroups(cells):networks(v.networks)||message('No saved scan results.')));}
    function whitelist(){var st=s.whitelist&&(s.whitelist.state||(s.whitelist.feature_909?s.whitelist:null));return h('div',{},
        enforcementPanel(),
        panel('Running LTE whitelist','Direct modem and installed-package verification',h('div',{},!can('whitelist')?notOffered(['caWhitelist']):s.readError.whitelist?message(s.readError.whitelist,'error'):st?h('div',{},
            h('p',{},'Active profile: '+st.active_sbpid+(st.operator?' ('+st.operator+')':'')+' · Feature 909: '+st.feature_909+(st.ca_switch==null?'':' · CA switch: '+(st.ca_switch?'on':'off'))),
            h('p',{},'Running combinations: '+st.running_combos+(st.ondisk_package_combos==null?'':' · Installed package: '+st.ondisk_package_combos+' · '+(st.result|| (st.applied?'Applied':'Not verified')))),
            h('details',{},h('summary',{},'View running combinations'),h('pre',{class:'sc-control-result'},(st.combos||[]).join('\n')))):message('Whitelist state is unavailable. Refresh to retry.'))),
        !can('whitelist')?null:panel('Whitelist editor','LTE operator package · Feature 909',h('div',{},
            h('textarea',{class:'sc-combo-editor',rows:9,placeholder:'One CA combination per line',oninput:function(e){s.text=e.target.value;s.validation=null;}},s.text),
            h('div',{class:'sc-control-actions'},button('Validate',function(){action(function(){return call('validate_whitelist',{data:{text:s.text,strict:true,expand:false,minul:0,maxul:2}}).then(function(v){s.validation=v;});});}),
                button('Expand combinations',function(){action(function(){return call('validate_whitelist',{data:{text:s.text,strict:true,expand:true,minul:0,maxul:2}}).then(function(v){s.validation=v;if(!v.error)s.text=(v.combos||[]).join('\n');});});}),
                button('Build package',function(){submit('wl_build',{text:s.text,strict:true,expand:false,minul:0,maxul:2,name:''});},!s.validation||!!s.validation.error||!(s.validation.combos||[]).length),
                button('Build clear package',function(){submit('wl_clear_build',{}); })),
            s.validation?h('div',{},s.validation.error?message(s.validation.error,'error'):message((s.validation.combos||[]).length+' combinations validated.'),
                s.validation.size?h('p',{class:'sc-note'},s.validation.size.used_bytes+' of '+s.validation.size.limit_bytes+' bytes used · '+s.validation.size.pct_used+'% · '+(s.validation.size.fits?'Fits modem capacity':'Exceeds modem capacity')):null,(s.validation.warnings||[]).map(function(w){return message(w);})):null)),
        !can('whitelist')?null:panel('Install a package','Installation is separate from activation and verification',h('div',{},
            h('select',{onchange:function(e){s.selected=e.target.value;}},h('option',{value:''},'Choose a package'),s.packages.map(function(p){return h('option',{value:p.name,selected:s.selected===p.name},p.name+(p.error?' · invalid':''));})),
            h('label',{class:'sc-control-label'},h('input',{type:'checkbox',checked:s.clear,onchange:function(e){s.clear=e.target.checked;}}),' This is a clear package: disable feature 909'),
            h('div',{class:'sc-control-actions'},button('Preview installation',function(){action(function(){return call('submit',{kind:'wl_preview',data:{package:s.selected,clear:s.clear},confirmed:true}).then(function(job){s.job=job;});});},!s.selected),
                button('Install package',function(){submit('wl_deploy',{package:s.selected,clear:s.clear},'Install this CA whitelist package? The existing helper saves a backup. A separate modem reboot will be needed to activate and verify it.');},!s.selected)),
            can('reboot')?h('div',{},h('p',{class:'sc-note'},'An installed package applies when the modem restarts. Return here afterwards to check the running list.'),h('div',{class:'sc-control-actions'},button('Restart modem to apply',function(){review('reboot');})),reviewed(['reboot'])):h('p',{class:'sc-note'},'After installation, use ',h('a',{href:L.url('admin/system/reboot')},'LuCI System → Reboot'),', then return here and refresh to verify the running list.'))));}
    function copyCell(c){if(!c||typeof c!=='object')return null;var out={};['slot','rat','pci','channel','band','scs'].forEach(function(k){if(typeof c[k]==='string'&&c[k].length<=16)out[k]=c[k];});return out.channel||out.pci?out:null;}
    function copyCells(rows){return Array.isArray(rows)?rows.slice(0,32).filter(function(c){return c&&(c.rat==='lte'||c.rat==='nr')&&['band','channel','pci'].every(function(k){return typeof c[k]==='string'&&c[k].length<=16;});}).map(function(c){return{rat:c.rat,band:c.band,channel:c.channel,pci:c.pci};}):[];}
    var timer=typeof window.setInterval==='function'?window.setInterval(function(){if(!o.connected()){if(typeof window.clearInterval==='function')window.clearInterval(timer);return;}if(!visible||!s.job||s.job.done)return;
        call('get_state',{area:'job'}).then(function(job){var finished=job.done;s.job=job;return visible==='scan'?call('get_state',{area:'scan'}).then(function(v){s.scan=v;}):finished?reload(visible):null;}).then(draw).catch(fail);
    },2000):null;
    return{getCellDraft:function(){return{cellMode:s.cellMode,cells:copyCells(s.cells),multiCells:copyCells(s.multiCells),cell:copyCell(s.cell)};},restoreCellDraft:function(d){if(!d||typeof d!=='object')return;var single=copyCells(d.cells);if(single.length===1)s.cells=single;var one=copyCell(d.cell);if(one)s.cell=one;s.multiCells=copyCells(d.multiCells);s.cellMode=d.cellMode==='multi'?'multi':'single';},setVisible:function(page){visible=['options','scan','whitelist'].includes(page)?page:null;},refresh:function(){if(visible)action(function(){return reload(visible);});},
        render:function(page){visible=page;if(!s.loaded[page]){s.loaded[page]=true;action(function(){return load(page);});}
            return h('div',{},s.error?message(s.error,'error'):null,h('div',{class:'sc-control-actions'},button('Refresh '+(page==='options'?'settings':page==='scan'?'scan results':'whitelist'),function(){action(function(){return reload(page);});})),
                summary(),page==='options'?locks():page==='scan'?scan():whitelist());}};
}
return baseclass.extend({create:create});
