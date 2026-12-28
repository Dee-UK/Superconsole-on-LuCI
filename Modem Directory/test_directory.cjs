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
  if (file) assert.match(file, /^data\/records-\d+\.js$/);
  vm.runInContext(file ? read(file) : script.textContent, context);
}
assert.equal(vm.runInContext('all.length',context),2176);
assert.equal(vm.runInContext('byKey.size',context),2176);
location.hash = '#MIPC-040F';
assert.equal(vm.runInContext('visit()',context),true);
const query = document.getElementById('query');
query.value = 'ECACOMB';
query.oninput();
assert.ok(vm.runInContext("rows.some(row => row.key === 'ECACOMB')",context));
console.log('All 2,176 keys, message navigation and command search passed.');
