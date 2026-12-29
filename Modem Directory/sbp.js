// Offline SBP catalogue. Profile values come only from user input.
'use strict';
const SBP = (() => {
 const highlights = {
  909: {
   title:'LTE carrier aggregation whitelist',
   related:[990,1353,'ECACOMB']
  },
  990: {
   title:'EN-DC whitelist enforcement',
   related:[1353,909,'ECACOMB']
  },
  1056: {
   title:'EN-DC transmit power boost',
   related:[1281,1710,1734,'SBP-DATA-98','SBP-DATA-211']
  },
  1281: {
   title:'Release 16 full transmit power capability',
   related:[1056,1734]
  },
  1353: {
   title:'EN-DC and NR SA whitelist fallback matching',
   related:[990,909,'ECACOMB']
  },
  1629: {
   title:'NR downlink and uplink 64QAM MCS table support',
   related:['EDMFAPP 6,4']
  },
  1710: {
   title:'PLMN-specific control of π/2-BPSK power boosting',
   related:[1056,1734]
  },
  1734: {
   title:'Higher power limit for inter-band NR uplink aggregation',
   related:[1056,1281,'SBP-DATA-211']
  }
 };
 // Search titles interpret the symbol only. They do not assert a setting or its effect.
 const radioNames={
  SBP_LTE_DL_MIMO_DISABLE:'LTE downlink MIMO disable flag',
  SBP_LTE_FILTER_WEAK_SUBBAND:'LTE weak subband filtering',
  SBP_LTE_MRU_SEARCH:'LTE search using recently used frequencies',
  SBP_LTE_FAST_POWER_ON_SEARCH:'Fast LTE search at power-on',
  SBP_FAST_SCAN_STORED_LIST_SUPPORT:'Fast scan of the stored network list',
  SBP_VZW_ENDC_PWR_24P5DBM:'Verizon EN-DC power setting labelled 24.5 dBm',
  SBP_ENDC_PWR_24DBM:'EN-DC power setting labelled 24 dBm',
  SBP_NR_CA_FALLBACK_BAND_WIDTH_CLASS:'NR carrier aggregation bandwidth class fallback',
  SBP_CSM_ANTENNA_SELECTION_IMPROVE:'CSM antenna selection',
  SBP_REPORT_NR_SIGNAL_ONLY_WHEN_ENDC:'NR signal reporting during EN-DC',
  SBP_LTE_GLOBAL_ENDC_CONFIG:'Global LTE configuration for EN-DC',
  SBP_SKIP_GLOBAL_SKU_CA_BAND_CUSTOMIZATION:'Carrier aggregation band customisation for global models',
  SBP_ERRC_SA_TPUT_LTE_PREFER_B3:'LTE Band 3 preference for throughput',
  SBP_DISABLE_NR_MEAS_FOR_LTE_PREFER_IN_VIDLE:'NR measurement suppression with LTE preference in VIDLE',
  SBP_NR_CUSTOM_PREFER_CELL_MEAS_RPT:'NR preferred cell measurement reporting',
  SBP_ERRC_CUSTOM_PREFER_CELL_MEAS_RPT:'LTE preferred cell measurement reporting',
  SBP_NR_CAP_DISABLE_PUSCH_LBRM:'NR uplink PUSCH limited buffer rate matching capability',
  SBP_UE_CAP_SRS_TXPORTSWITCH:'UE capability for SRS transmit port switching',
  SBP_NR_CUSTOM_ENABLE_BAND_BY_PLMN:'NR band selection by network',
  SBP_NR_CUSTOM_ENABLE_BAND_BY_PLMN_FOR_ROAMING:'NR band selection by network while roaming',
  SBP_NR_CUSTOM_ENABLE_BAND_BY_PLMN_UNDER_TEST_SIM:'NR band selection by network with a test SIM',
  SBP_ENABLE_ENDC_DEACTIVATE_WHEN_THERMAL_CONTROL:'EN-DC deactivation during thermal control',
  SBP_NR_PBCH_DECODE_SSB_INDEX_CORRECTION:'NR synchronisation block index correction during PBCH decoding',
  SBP_ENABLE_NR_SCELL_DEFAULT_REPORT:'Default NR secondary cell reporting',
  SBP_NR_BANDWIDTH_MAX_BOUNDARY:'Upper NR bandwidth boundary',
  SBP_NR_EVENT_A3_OFFSET_ADJUST:'NR event A3 measurement offset adjustment',
  SBP_NR_EVENT_A5_OFFSET_ADJUST:'NR event A5 measurement offset adjustment',
  SBP_CHECK_CALL_DOMAIN_WHEN_DISABLE_NR_B1:'Call domain check when disabling NR event B1',
  SBP_NRRC_DETECT_HO_FAILURE_TIMER_INTERVAL:'NR handover failure detection interval',
  SBP_NRRC_DETECT_HO_FAILURE_COUNTER:'NR handover failure counter',
  SBP_WORLD_MODE:'World mode byte'
 };
 const labels={P35:'MC7510',P44:'Y5',E5:'E5'};
 const roms={P44:sbpP44,E5:sbpE5};
 const buildsList=Object.keys(labels);
 const lengths={P35:[224,230],P44:[190,180],E5:[Math.ceil(sbpE5.features.length/8),sbpE5.fields.length]};
 const buildName=b=>b==='E5'?'E5 · P39':labels[b]+' · '+b;
 const groups=[buildsList,['P35','P44'],['P35','E5'],['P44','E5']];
 const group=()=>groups[$('sbpPair').selectedIndex]||buildsList;
 function membership(r,subset){
  const present=subset.filter(b=>r.sbp.layout[b]);
  const moved=new Set(present.map(b=>r.sbp.layout[b].num)).size>1;
  return {present,shared:present.length>1,moved};
 }
 const records=[],byName=new Map(),positions=new Map();
 const suffix=(byte,bit)=>byte+(bit===null?'':'.'+bit);
 const keyFor=(b,flag,num)=>'SBP-'+(b==='P35'?'':b+'-')+(flag?'':'DATA-')+num;
 function insert(b,flag,num,symbol,text='',values=[]){
  const key=keyFor(b,flag,num), type=flag?'Feature':'Data';
  const [byte,bit]=flag?[num>>3,num&7]:String(num).split('.').map(Number);
  const name=symbol.toUpperCase();
  const entries=byName.get(name)||[];
  // A symbol can switch from a flag to a multivalued field between releases.
  let r=entries.find(x=>x.typed===symbol&&x.sbp.flag===flag);
  if(!r){
   const info=b==='P35' && flag && highlights[num] || {};
   const words=[symbol,...values.map(v=>v[1])];
   if(flag&&[783,909,990,1016,1353].includes(num)&&b==='P35')words.push('carrier aggregation CA combinations');
   if(flag&&[990,1353].includes(num)&&b==='P35')words.push('EN-DC ENDC NSA whitelist allow list');
   if(flag&&[1056,1281,1710,1734].includes(num)&&b==='P35')words.push('uplink transmit power TX power');
   r={
    key,kind:'SBP',typed:symbol,title:info.title||text||radioNames[symbol]||symbol.replace(/^SBP_/,'').replaceAll('_',' '),
    topic:flag?'SBP features':'SBP data fields',kinds:'',proof:b==='P35'?'V':'N',
    sbp:{flag,values,layout:{},type},
    implementation:{},observations:{},words,desc:info.title?[text]:[],
    used:b==='P35'&&flag&&[909,990,1353].includes(num)?['Y5','MC7510']:[],
    related:['ESBP',...(info.related||[]).map(x=>typeof x==='number'?'SBP-'+x:x),'MIPC-0063','MIPC-0064'],
    forms:[],notes:[],open:[],warn:[],places:[]
   };
   for(const other of entries){
    other.related.push(key);r.related.push(other.key);
    const warning='This symbol changes type between builds. Follow the other entry under See also for its separate mapping.';
    other.warn.push(warning);r.warn.push(warning);
   }
   entries.push(r);byName.set(name,entries);records.push(r);
  }
  if(r.sbp.layout[b]||positions.has(key))throw Error('Duplicate SBP mapping '+key);
  positions.set(key,r.key);
  r.sbp.layout[b]={num:String(num),byte,bit:bit??null};
  r.words.push(b+' '+type+' '+num,labels[b]+' '+type+' '+num);
  r.implementation[b]=b==='P35'?'schema':'table';
 }
 for(const [id,symbol,text,off,on] of sbpCatalog.features)insert('P35',true,id,symbol,text,[[0,off],[1,on]]);
 for(const [byte,bit,symbol,text,values] of sbpCatalog.fields)insert('P35',false,suffix(byte,bit),symbol,text,values);
 for(const [b,rom] of Object.entries(roms)){
  rom.features.forEach((symbol,id)=>insert(b,true,id,symbol));
  rom.fields.forEach((symbol,id)=>insert(b,false,id,symbol));
 }
 for(const r of records){
  const {layout,type}=r.sbp;
  const names=buildsList.filter(b=>layout[b]);
  r.sbp.label=type+' · '+names.map(b=>labels[b]+' '+layout[b].num).join(' · ');
  r.sbp.groups=groups.map(g=>membership(r,g));
 }
 function lookup(input,defaultBuild='P35'){
  const s=input.trim().toUpperCase();
  const numeric=/^(?:AT)?\+?ESBP\s*=\s*([34])\s*,\s*(\d{1,4})$/.exec(s);
  if(numeric)return lookup(defaultBuild+(numeric[1]==='4'?' DATA ':' ')+numeric[2]);
  const cmd=/^(?:AT)?\+?ESBP\s*=\s*([5-8])\s*,\s*["“]([A-Z0-9_]+)["”]/.exec(s);
  const entries=byName.get(cmd?cmd[2]:s);
  if(entries){
   if(cmd)return entries.find(r=>r.sbp.flag===(Number(cmd[1])%2===1))?.key||'ESBP';
   if(entries.length===1)return entries[0].key;
   return 'symbol '+s;
  }
  const m=/^(?:SBP[ _-]*)?(?:(MC7510|P35|Y5|P44|E5|P39)[ _-]*)?(?:SBP[ _-]*)?(?:(FEATURE|DATA)[ _-]*)?(\d{1,4}(?:\.[0-7])?)$/.exec(s);
  if(!m)return null;
  const b=m[1]?({MC7510:'P35',Y5:'P44',P39:'E5'}[m[1]]||m[1]):defaultBuild;
  const slot=keyFor(b,m[2]!=='DATA',m[3]);
  return positions.get(slot)||slot;
 }
 // Byte 8 has a single name in P44 and individual field names in the P35 metadata.
 const world=byName.get('SBP_WORLD_MODE')[0];
 for(const r of records.filter(r=>r.key.startsWith('SBP-DATA-8.'))){
  world.related.push(r.key);
  r.related.push(world.key);
 }
 const snapshots={};
 function parse(text,b){
  const re=/^\s*(?:AT response:\s*)?\+ESBP:\s*\d+\s*,\s*\d+\s*,\s*"([0-9a-f]+)"\s*,\s*"([0-9a-f]+)"\s*$/i;
  const replies=text.split(/\r?\n/).filter(line=>/\+ESBP\s*:/i.test(line));
  const m=replies.length===1 && re.exec(replies[0]);
  if(!m||lengths[b].some((bytes,i)=>m[i+1].length!==2*bytes))return null;
  return m.slice(1).map(hex=>Uint8Array.from(hex.match(/../g),pair=>parseInt(pair,16)));
 }
 function value(r,b='P35'){
  const loc=r.sbp?.layout[b],snap=snapshots[b];
  if(!snap||!loc||!builds().includes(b))return null;
  const {byte,bit}=loc,v=snap[r.sbp.flag?0:1][byte];
  return bit===null?v:(v>>bit)&1;
 }
 const active=r=>r.sbp.groups[tab===SBP_TAB?$('sbpPair').selectedIndex:0];
 function listLabel(r){
  const {type,layout}=r.sbp;
  return type+' · '+active(r).present.map(b=>labels[b]+' '+layout[b].num).join(' · ');
 }
 const loaded=()=>(tab===SBP_TAB?group():buildsList).filter(b=>builds().includes(b)&&snapshots[b]);
 function badge(r){
  const vals=loaded().filter(b=>r.sbp.layout[b]).map(b=>b+' · '+value(r,b));
  if(vals.length)return [vals.join(' / '),'good'];
  const {present,shared,moved}=active(r);
  if(!shared)return [labels[present[0]]+' only',''];
  return moved?['Different IDs','set']:['Same ID','good'];
 }
 function detail(d,r){
  const {flag,values,layout,type}=r.sbp;
  const section=block(d,flag?'Feature IDs and bit positions':'Data offsets');
  const cards=add(section,'div','sbp-cards');
  for(const b of buildsList){
   const loc=layout[b],card=add(cards,'div','sbp-card');
   add(card,'strong','',buildName(b));
   if(!loc){add(card,'p','small','No matching '+type.toLowerCase()+' name');continue}
   const {num,byte,bit}=loc;
   add(card,'div','sbp-num',type+' '+num);
   const pos=bit===null?' · 8 bits':' · bit '+bit+' · mask 0x'+(1<<bit).toString(16).padStart(2,'0').toUpperCase();
   add(card,'p','small',(flag?'Bitmap':'Data')+' byte '+byte+pos);
   if(b==='P35')add(card,'p','small','Record byte '+(byte+4));
   if(b==='E5')add(card,'p','small','Archived image · untested on hardware');
   const v=value(r,b);
   if(v!==null){
    const matches=b==='P35'?values.filter(([code])=>code===v).map(([,t])=>t):[];
    add(card,'p','sbp-value','Pasted '+b+' value '+v+(matches.length?' · '+matches.join(' / '):''));
   }
  }
  if(r.sbp.groups[0].shared)add(section,'p','small','Matched by name and type. Behaviour may differ between builds.');
  if(flag){
   const others=[];
   for(const num of new Set(Object.values(layout).map(loc=>loc.num))){
    for(const target of buildsList){
     const key=positions.get(keyFor(target,true,num));
     if(key&&key!==r.key)others.push([target,num,key]);
    }
   }
   if(others.length){
    const panel=add(section,'details','small');
    add(panel,'summary','','What do these numbers mean on the other modems?');
    for(const [target,num,key] of others){
     const line=add(panel,'p');
     line.append(labels[target]+' '+num+' · ');
     link(line,key,byKey.get(key).typed);
    }
   }
  }
  if(layout.P35){
   const legend=block(d,'MC7510 P35 value labels');
   if(!values.length)add(legend,'p','small','The inventory gives no mapping for this byte.');
   for(const [code,text] of values){
    const line=row(legend,String(code));
    if(code===value(r))line.parentNode.classList.add('sbp-match');
    add(line,'span','',text||'No label recorded');
   }
  }else add(section,'p','small','The title comes from the firmware symbol. Value labels and radio effects remain unverified.');
  if(flag||layout.P35?.bit==null){
   const read=add(d,'details','sbp-read');
   add(read,'summary','','Read by name');
   add(read,'code','wire','AT+ESBP='+(flag?'7':'8')+',"'+r.typed+'"');
   add(read,'p','small','A build may reject a name. Check support on the target firmware.');
  }
 }
 const comparisons=[
  ['All mappings',()=>true],
  ['Whitelist controls',r=>r.sbp.flag&&['909','990','1353'].includes(r.sbp.layout.P35?.num)],
  ['Shared names',r=>active(r).shared],
  ['Different IDs',r=>active(r).moved],
  ['Same ID',r=>active(r).shared&&!active(r).moved],
  ...buildsList.map(b=>[labels[b]+' only',r=>!active(r).shared&&active(r).present[0]===b]),
  ['In every selected build',r=>active(r).present.length===group().length],
  ['Pasted differences',r=>new Set(loaded().map(b=>value(r,b)).filter(v=>v!==null)).size>1]
 ];
 // Build the compact comparison from the same rows that populate the detail cards.
 function comparisonTable(){
  const table=$('sbpTable');
  table.parentNode.scrollTop=0;
  table.replaceChildren();
  const head=add(add(table,'thead'),'tr');
  const compare=$('sbpCompare').selectedIndex===comparisons.length-1;
  const title=compare?' · pasted':'';
  const selected=compare?loaded():group();
  table.classList.toggle('three',selected.length===3);
  for(const label of ['Symbol',...selected.map(b=>labels[b]+title)]){
   add(head,'th','',label).scope='col';
  }
  const body=add(table,'tbody');
  for(const r of rows){
   const tr=add(body,'tr');
   const button=add(add(tr,'td'),'button','',r.typed);
   button.onclick=()=>{
    $('sbpOverview').open=false;
    history.replaceState(null,'','#'+encodeURIComponent(r.key));
    visit();
   };
   for(const b of selected){
    const {layout,type}=r.sbp;
    const cell=add(tr,'td');
    if(!layout[b]){cell.textContent='—';continue}
    add(cell,'span','',type+' '+layout[b].num);
    const n=compare?value(r,b):null;
    if(n!=null)add(cell,'strong','',String(n));
   }
  }
 }
 function updateOverview(){
  $('sbpOverview').hidden=!rows.length;
  $('sbpOverview').querySelector('summary').textContent='Compare '+rows.length.toLocaleString('en-GB')+(rows.length===1?' entry':' entries')+' in a table';
  if($('sbpOverview').open)comparisonTable();
 }
 function controls(){
  $('sbpOverview').ontoggle=()=>{if($('sbpOverview').open)comparisonTable()};
  const compare=$('sbpCompare'),input=$('sbpInput'),status=$('sbpStatus'),source=$('sbpSource');
  const pair=$('sbpPair');
  for(const g of groups)add(pair,'option','',g===buildsList?'All three modems':g.map(b=>labels[b]).join(' ↔ '));
  pair.selectedIndex=0;
  pair.onchange=()=>{
   compare.selectedIndex=stateIndexForGroup(compare.selectedIndex);
   $('scope').selectedIndex=0;
   $('sbpState').selectedIndex=0;
   current='';render();
  };
  for(const [title] of comparisons)add(compare,'option','',title);
  for(const b of buildsList){
   add(source,'option','',buildName(b));
   const rows=records.filter(r=>r.sbp.layout[b]);
   const n=rows.filter(r=>r.sbp.flag).length;
   add($('sbpTotals'),'span','small',buildName(b)+'  —  '+n.toLocaleString('en-GB')+' features, '+(rows.length-n)+' data fields');
  }
  compare.selectedIndex=source.selectedIndex=0;
  $('sbpWhitelist').onclick=()=>{
   history.replaceState(null,'','#SBP-compare');
   visit();
  };
  $('sbpDecode').onclick=()=>{
   const b=buildsList[source.selectedIndex],data=parse(input.value,b);
   input.value='';
   if(data){
    snapshots[b]=data;
    status.textContent=b+' profile loaded. Values stay in this tab.'+(b==='E5'?' The E5 byte layout is provisional.':'');
    $('sbpState').selectedIndex=0;
    render();
   }else{
    delete snapshots[b];
    render();
    status.textContent='Expected one '+b+' reply with '+lengths[b][0]+' feature bytes and '+lengths[b][1]+' data bytes. No values loaded for '+b+'.';
   }
  };
  $('sbpForget').onclick=()=>{
   for(const b of buildsList)delete snapshots[b];
   input.value='';status.textContent='Readbacks cleared.';render();
  };
  source.onchange=()=>{status.textContent='';input.value=''};
  compare.onchange=$('sbpState').onchange=()=>{
   history.replaceState(null,'',compare.selectedIndex===1?'#SBP-compare':'#');
   current='';render();
  };
  $('sbpBrowse').onclick=()=>{history.replaceState(null,'','#');setTab(SBP_TAB)};
 }
 function stateIndexForGroup(i){
  const b=buildsList[i-5];
  return b&&!group().includes(b)?0:i;
 }
 function syncScope(){
  const pair=$('sbpPair'),scope=builds();
  if(scope.length===1&&!group().includes(scope[0]))pair.selectedIndex=0;
  const g=group();
  if(pair.dataset.last!==g.join()){
   const flags=records.filter(r=>r.sbp.flag&&active(r).shared);
   const n=flags.filter(r=>active(r).moved).length;
   $('sbpCounts').textContent=flags.length.toLocaleString('en-GB')+' shared features · '+n.toLocaleString('en-GB')+' with different IDs';
   pair.dataset.last=g.join();
  }
  const visible=loaded(),state=$('sbpState'),compare=$('sbpCompare');
  compare.selectedIndex=stateIndexForGroup(compare.selectedIndex);
  buildsList.forEach((b,i)=>{compare.children[5+i].disabled=!g.includes(b)});
  $('sbpWhitelist').setAttribute('aria-pressed',String(compare.selectedIndex===1));
  const profiles=buildsList.filter(b=>snapshots[b]);
  const single=scope.length===1;
  const source=$('sbpSource');
  $('sbpDecoder').hidden=!builds().some(b=>lengths[b]);
  buildsList.forEach((b,i)=>{source.children[i].disabled=!g.includes(b)});
  if((single&&lengths[scope[0]]&&source.selectedIndex!==buildsList.indexOf(scope[0]))||!g.includes(buildsList[source.selectedIndex])){
   source.selectedIndex=buildsList.indexOf(single&&lengths[scope[0]]?scope[0]:g[0]);source.onchange();
  }
  source.disabled=single;
  $('sbpForget').hidden=$('sbpSnapshot').hidden=!profiles.length;
  $('sbpSnapshot').textContent='Loaded · '+profiles.join(' + ');
  // Retain the model in the filter label so the bitmaps stay independent.
  const choices=['All values',...visible.flatMap(b=>[b+' bit 0',b+' bit 1'])];
  if(state.dataset.models!==visible.join()){
   state.replaceChildren();for(const t of choices)add(state,'option','',t);
   state.selectedIndex=0;state.dataset.models=visible.join();
  }
  state.hidden=!visible.length;
  compare.lastElementChild.disabled=visible.length<2;
  if(visible.length<2&&compare.selectedIndex===comparisons.length-1)compare.selectedIndex=0;
 }
 function matches(r){
  const i=$('sbpState').selectedIndex-1;
  return active(r).present.length>0&&comparisons[$('sbpCompare').selectedIndex][1](r)&&(i<0||r.sbp.flag&&value(r,loaded()[i>>1])===(i&1));
 }
 return {records,lookup,listLabel,detail,controls,syncScope,value,matches,badge,positions,updateOverview};
})();
