'use strict';
const assert = require('node:assert/strict');
const path = require('node:path');
const { runtime } = require('../../ui/tests/ui_test.cjs');
const resourceRoot = path.join(__dirname, '../root/www/luci-static/resources');
(async () => {
    const values = {};
    class DisplayMap {
        constructor(config) { assert.equal(config, 'superconsole_display'); }
        section(type, name, kind) {
            assert.deepEqual([type, name, kind], ['NamedSection', 'main', 'display']);
            return { option: (option, field) => {
                const choices = values[field] = [];
                return { value: key => choices.push(key) };
            } };
        }
        render() { return values; }
    }
    const displayView = runtime({}, { resourceRoot, builtins: { form: {
        Map: DisplayMap, NamedSection: 'NamedSection', ListValue: 'ListValue'
    } } }).load('view.system.superconsole-display');
    await displayView.render();
    assert.deepEqual(values.interval, ['2', '5', '15', '30']);
    assert.deepEqual(values.brightness, ['0', '1', '2', '3', '4', '5', '6', '7', '8']);
    console.log('Signal display settings passed');
})().catch((e) => { console.error(e); process.exitCode = 1; });
