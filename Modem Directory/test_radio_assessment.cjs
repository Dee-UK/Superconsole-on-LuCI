// Local DOM regression test. Uses the same offline linkedom package as the directory audit.
const {parseHTML}=require('linkedom'),fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const path=require('path');
const {document}=parseHTML(fs.readFileSync(path.join(__dirname,'radio-assessment.html'),'utf8'));
const get=id=>document.getElementById(id);
vm.runInNewContext(document.querySelector('script').textContent,{document});
const history=()=>get('rows').textContent;
const select=(id,k)=>get(id).children[k].click();
assert.equal(get('cases').children.length,3);
assert.equal(get('feed').children.length,17);
assert.match(history(),/Scheduled/);
assert.match(history(),/Measured · no report/);
assert.match(get('clock').textContent,/1,585/);
let steps=0;
for(let k=0;k<3;k++){
 select('cases',k);
 const n=[17,7,2][k];
 assert.equal(get('feed').children.length,n);
 get('first').click();
 assert.equal(get('rows').children.length,[3,3,4][k]);
 assert.equal(get('prev').disabled,true);
 for(let i=0;i<n;i++){
  select('feed',i);
  assert.equal(get('step').value,String(i));
  assert.equal(get('index').textContent,(i+1)+' of '+n);
  assert.equal(get('feed').querySelectorAll('[aria-current="step"]').length,1);
  assert(!/undefined|NaN|null/.test(history()));
  steps++;
 }
 assert.equal(get('next').disabled,true);
 assert.equal(get('rows').children.length,[9,7,9][k]);
}
assert.equal(get('rows').querySelectorAll('.Neighbour').length,5);
select('cases',0);
get('first').click();
assert.doesNotMatch(history(),/628032|2850|Measured|Scheduled/);
get('next').click();
assert.match(history(),/2850/);
get('step').value='2';get('step').oninput();
assert.match(history(),/Best B1/);
assert.doesNotMatch(history(),/628032|Serving/);
select('feed',4);assert.match(history(),/628032/);
assert.equal(get('rows').querySelectorAll('.Configured').length,2);
select('feed',8);assert.equal(get('rows').querySelectorAll('.Serving').length,2);
get('last').click();get('prev').click();
assert.equal(get('rows').querySelectorAll('.Measured').length,3);
select('cases',1);
select('feed',1);assert.match(history(),/154570/);
select('feed',3);assert.doesNotMatch(history(),/Reported|Code 41/);
select('feed',4);assert.equal(get('rows').querySelectorAll('.Reported').length,1);
get('first').click();assert.doesNotMatch(history(),/Code 41|Reported|154570/);
for(const a of document.querySelectorAll('a'))assert(fs.existsSync(path.join(__dirname,a.getAttribute('href'))));
console.log('All '+steps+' replay steps, session switching, button and slider controls, state and links passed.');

