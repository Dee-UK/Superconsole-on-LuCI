#!/usr/bin/env node
// Render the real SuperConsole pages from replies recorded on a unit
// (tools/superconsole-acceptance.py --record DIR): the browser's data through the browser's
// page code. Prints each page's text; exits 1 if a page shows a rendering artefact or an
// unavailable/error message where the recorded reply was a success.
'use strict';
const fs = require('fs');
const path = require('path');
const { runtime, settle } = require('./ui_test.cjs');
const dir = process.argv[2];
if (!dir) { console.error('usage: render_recorded.cjs DIR'); process.exit(2); }
const replies = {};
for (const f of fs.readdirSync(dir).filter((n) => n.endsWith('.json')))
    replies[f.replace(/\.json$/, '')] = JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8'));
replies['session.access'] = true;
const ARTEFACT = /undefined|NaN|\[object Object\]/;
const BAD = /temporarily unavailable|not available in this release|does not provide [a-z_]+\.[a-z_]+|Unsupported operation|failed with ubus/i;
(async () => {
    let bad = 0;
    for (const page of [ 'status', 'carriers', 'locks', 'scan', 'whitelist', 'at' ]) {
        const rt = runtime(replies);
        const v = rt.load('view.superconsole.' + page);
        const root = v.render(await v.load());
        await settle(10);
        const text = root.text.replace(/\s+/g, ' ').replace(/^\.sc-radio-native\{[^}]*\}\s*/, '');
        const problem = ARTEFACT.test(text) || BAD.test(text);
        if (problem) bad++;
        console.log('=== ' + page + (problem ? '  [PROBLEM]' : '') + '\n' + text.slice(0, 1600) + '\n');
    }
    process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e.stack); process.exit(1); });
