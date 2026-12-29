// Offline interaction check. Install linkedom outside this checkout.
const {parseHTML, HTMLElement} = require('linkedom');
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const path = require('node:path');
const read = name => fs.readFileSync(path.join(__dirname, name), 'utf8');
const {document} = parseHTML(read('Modem Directory.html'));
const location = {hash: ''};
const context = vm.createContext({
  document, location, innerWidth: 1280, history: {replaceState() {}},
  scrollTo() {}, addEventListener() {}, ResizeObserver: class {observe() {}},
});
HTMLElement.prototype.scrollIntoView = () => {};
for (const node of document.querySelectorAll('select')) node.selectedIndex = 0;
for (const node of document.querySelectorAll('input')) node.value = '';
for (const script of document.querySelectorAll('script')) {
  if (script.id === 'data') continue;
  const file = script.getAttribute('src');
  if (file && file !== 'sbp.js') assert.match(file, /^data\/records-\d+\.js$/);
  vm.runInContext(file ? read(file) : script.textContent, context);
}
assert.equal(vm.runInContext('all.length',context),4370);
assert.equal(vm.runInContext('byKey.size',context),4370);
location.hash = '#MIPC-040F';
assert.equal(vm.runInContext('visit()',context),true);
const query = document.getElementById('query');
query.value = 'ECACOMB';
query.oninput();
assert.ok(vm.runInContext("rows.some(row => row.key === 'ECACOMB')",context));
console.log('All 4,370 keys, message navigation and command search passed.');

const run = source => vm.runInContext(source,context);
const element = id => document.getElementById(id);
const search = value => {
  query.value = value;
  query.oninput();
  return run('rows.map(r=>r.key).join(",")');
};
const detail = () => element('detail').textContent;
assert.equal(run('sbpCatalog.version'),run('db.roms.P35.version'));
assert.equal(run('sbpP44.version'),run('db.roms.P44.version'));
assert.equal(run('sbpP44.digest'),run('db.roms.P44.digest'));
assert.equal(run('SBP.records.length'),2194);
assert.equal(run('SBP.positions.size'),5346);
assert.ok(run('sbpE5.features.every((name,id)=>sbpP44.features[id]===name&&byKey.get(SBP.lookup("P39 "+id)).typed===name)'));
assert.ok(run('sbpE5.fields.every((name,id)=>sbpP44.fields[id]===name&&byKey.get(SBP.lookup("E5 data "+id)).typed===name)'));
assert.ok(run('sbpP44.features.every((name,id)=>byKey.get(SBP.lookup("P44 "+id)).typed===name)'));
assert.ok(run('sbpP44.fields.every((name,id)=>byKey.get(SBP.lookup("Y5 data "+id)).typed===name)'));
assert.equal(run('new Set(SBP.records.map(r=>r.typed)).size'),2193);
assert.ok(run('SBP.records.every(r=>r.related.every(k=>byKey.has(k)) && SBP.lookup(`AT+ESBP=${r.sbp.flag?7:8},"${r.typed}"`)===r.key)'));
assert.ok(run('sbpCatalog.features.every(([id,name,text,a,b],i)=>id===i && name && text && a && b)'));
assert.equal(search('1101'),'SBP-1101,MIPC-1101');
assert.equal(search('0x1101'),'MIPC-1101');
assert.equal(search('MIPC-1101'),'MIPC-1101');
assert.equal(search('040F'),'MIPC-040F');
assert.equal(search('SBP-1101'),'SBP-1101');
assert.equal(search('1353'),'SBP-1353');
assert.equal(search('SBP feature 990'),'SBP-990');
assert.equal(search('AT+ESBP=7,"SBP_NA_ENDC_PWR_BOOST"'),'SBP-1056');
assert.match(detail(),/EN-DC transmit power boost/);
assert.equal(search('REMOVE_CLIR_PLUS_PREFIX'),'SBP-817');
assert.equal(search('SPB_RAC_DSPL_OPT_FOR_USER_PLMN_SEARCH'),'SBP-1454');
assert.equal(search('SBP_DATA_VAMOS'),'SBP-DATA-0');
assert.match(detail(),/AT\+ESBP=8,"SBP_DATA_VAMOS"/);
assert.equal(search('SBP 0'),'SBP-0');
assert.equal(search('AT+ESBP?').split(',')[0],'ESBP');
location.hash = '#SBP-990';
assert.ok(run('visit()'));
assert.equal(run('tab'),run('SBP_TAB'));
assert.equal(element('sbpTools').hidden,false);
assert.match(detail(),/byte 123 · bit 6 · mask 0x40/);
assert.match(detail(),/Y5/);
assert.match(detail(),/MC7510/);
assert.match(detail(),/EN-DC whitelist enforcement/);
element('scope').selectedIndex=1;
element('scope').onchange();
assert.equal(run('rows.length'),1699);
assert.equal(search('1050'),'SBP-990');
assert.equal(search('1211'),'SBP-1353');
assert.equal(search('978'),'SBP-909');
assert.equal(search('P44 1519'),'');
search('');
element('scope').selectedIndex=2;
element('scope').onchange();
assert.equal(run('rows.length'),2017);
assert.equal(search('EN-DC whitelist').includes('SBP-990'),true);
assert.equal(search('SBP 1629'),'SBP-1629');
assert.match(detail(),/64QAM/);

// Synthetic P35 profile. The bitmaps are independent and zero-based.
const flags=Buffer.alloc(224), fields=Buffer.alloc(230);
for(const id of [0,7,8,990,1629,1787]) flags[id>>3] |= 1<<(id&7);
fields[8]=0x20;
fields[78]=20;
const reply = '+ESBP: 0,11,"'+flags.toString('hex')+'","'+fields.toString('hex')+'"';
function paste(s) {
  element('sbpInput').value=s;
  element('sbpDecode').onclick();
  assert.equal(element('sbpInput').value,'');
}
paste('AT+ESBP?\r\n'+reply+'\r\nOK');
assert.match(detail(),/Pasted P35 value 1 · On/);
assert.equal(run('SBP.value(byKey.get("SBP-1787"))'),1);
assert.equal(search('SBP-DATA-8.5'),'SBP-DATA-8.5');
assert.match(detail(),/Pasted P35 value 1/);
assert.equal(search('SBP_NR_CA_MAX_BW'),'SBP-DATA-78');
assert.match(detail(),/Pasted P35 value 20 · 200 MHz/);
element('sbpState').selectedIndex=2;
element('sbpState').onchange();
assert.equal(search(''),'SBP-0,SBP-7,SBP-8,SBP-990,SBP-1629,SBP-1787');
element('scope').selectedIndex=1;
element('scope').onchange();
assert.equal(run('rows.length'),1699);
assert.equal(element('sbpDecoder').hidden,false);
assert.equal(element('sbpState').hidden,true);
assert.doesNotMatch(detail(),/Pasted P35 value/);
element('scope').selectedIndex=2;
element('scope').onchange();
assert.equal(element('sbpDecoder').hidden,false);
assert.equal(search('990'),'SBP-990');
assert.match(detail(),/Pasted P35 value 1/);
search('');
element('sbpForget').onclick();
assert.equal(run('rows.length'),2017);
assert.equal(run('SBP.value(byKey.get("SBP-990"))'),null);
search('990');
for(const bad of [reply.slice(0,-3)+'"',reply.replace('81','xx'),reply+'\n'+reply,'+ESBP: 1']){
  paste(bad);
  assert.equal(element('sbpSnapshot').hidden,true);
  assert.match(element('sbpStatus').textContent,/No values/);
}
run('setTab(SBP_TAB)');
assert.equal(search('P44 1050'),'SBP-990');
assert.match(detail(),/byte 131 · bit 2 · mask 0x04/);
assert.equal(search('P44 data 78'),'SBP-DATA-78');
assert.equal(search('P44 DATA 8'),'SBP-P44-DATA-8');
assert.equal(search('P35 DATA 8').split(',').length,6);
assert.equal(search('AT+ESBP=3,990'),'SBP-990');
assert.equal(search('AT+ESBP=4,78'),'SBP-DATA-78');
assert.equal(search('Y5 990'),run('SBP.lookup("SBP_C2K_FORBIDDEN_FOR_NON_CHINA_SIM")'));
assert.match(detail(),/other modem/);
assert.equal(search('Y5 1211'),'SBP-1353');
assert.equal(search('P35 1056'),'SBP-1056');
assert.match(detail(),/No matching feature name/);
assert.equal(search('SBP_EMM_RETRY_IDLE_MOB_TAU_WITH_5G_IDLE_SEC_CTXT').split(',').length,2);
assert.match(detail(),/changes type/);
location.hash='#SBP-P44-1050';
assert.ok(run('visit()'));
assert.equal(run('current'),'SBP-990');
const select=(id,i)=>{element(id).selectedIndex=i;element(id).onchange()};
// Each row gives total entries, shared, moved, same position and present in every build.
for(const [pair,expected] of [
  [2194,1674,1398,276,1478],
  [2194,1522,1398,124,1522],
  [2169,1478,1354,124,1478],
  [1699,1630,0,1630,1630]
].entries()){
  select('sbpPair',pair);
  for(const [j,i] of [0,2,3,4,8].entries()){
    select('sbpCompare',i);
    assert.equal(run('rows.length'),expected[j], 'pair '+pair+' filter '+i);
  }
}
select('sbpPair',1);
for(const [i,count] of [2194,3,1522,1398,124,495,177].entries()){
  select('sbpCompare',i);
  assert.equal(run('rows.length'),count);
}
// The simulated History API does not mutate location.
location.hash='#SBP-compare';
element('sbpWhitelist').onclick();
assert.equal(element('sbpTable').querySelectorAll('tbody tr').length,3);
assert.equal(element('sbpOverview').open,true);
element('sbpOverview').open=false;
assert.equal(element('sbpTable').querySelectorAll('thead th').length,4);
assert.equal(search('P44 1211'),'SBP-1353');
assert.doesNotMatch(detail(),/Pasted P44 value/);
select('sbpCompare',0);
search('990');
select('sbpSource',0);
paste(reply);
select('sbpSource',1);
paste(reply); // P35 length is wrong for the Y5. The MC7510 profile survives.
assert.match(element('sbpStatus').textContent,/190 feature bytes and 180/);
assert.match(detail(),/Pasted P35 value 1/);
const flags44=Buffer.alloc(190),fields44=Buffer.alloc(180);
for(const n of [0,1050,1211,1518])flags44[n>>3]|=1<<(n&7);
fields44[78]=19;
paste('+ESBP: 0,11,"'+flags44.toString('hex')+'","'+fields44.toString('hex')+'"');
assert.match(detail(),/Pasted P44 value 1/);
assert.equal(search('1353'),'SBP-1353');
assert.match(detail(),/Pasted P35 value 0/);
assert.match(detail(),/Pasted P44 value 1/);
select('sbpCompare',9);
assert.equal(search('P44 1050'),'');
assert.equal(search('P44 1211'),'SBP-1353');
assert.equal(search('P44 data 78'),'SBP-DATA-78');
assert.match(detail(),/Pasted P44 value 19/);
assert.equal(search('P35 1056'),'');
assert.equal(search('Y5 1518'),'');
element('sbpForget').onclick();
assert.equal(element('sbpCompare').selectedIndex,0);
assert.equal(run('SBP.value(byKey.get("SBP-990"),"P44")'),null);
run('setTab(SBP_TAB)');
select('scope',4);
assert.equal(run('rows.length'),1630);
assert.equal(element('sbpSource').selectedIndex,2);
assert.equal(search('1050'),'SBP-990');
assert.equal(search('P39 1211'),'SBP-1353');
assert.match(detail(),/Archived image/);
assert.equal(search('E5 1459'),'');
const flags39=Buffer.alloc(183),fields39=Buffer.alloc(171);
for(const n of [0,1050,1458])flags39[n>>3]|=1<<(n&7);
fields39[170]=73;
paste('+ESBP: 0,11,"'+flags39.toString('hex')+'","'+fields39.toString('hex')+'"');
for(const id of [0,1050,1458]){
  search('E5 '+id);
  assert.match(detail(),/Pasted E5 value 1/);
}
search('P39 data 170');
assert.match(detail(),/Pasted E5 value 73/);
element('sbpForget').onclick();
run('setTab(GUIDE)');
assert.ok(element('sbpTools').hidden);
assert.equal(element('guide').hidden,false);
console.log('SBP catalogue, IDs, scope, links and offline readback checks passed.');
