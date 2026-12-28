import * as fs from 'fs';
import { acquire } from '../lib/journal.uc';
let root = fs.mkdtemp('/tmp/sc-journal-XXXXXX');
let checks = 0;
function check(ok) { if (!ok) die('journal check failed'); checks++; }
function rejects(fn) { let rejected = false; try { fn(); } catch (e) { rejected = true; } check(rejected); }
function valid(record) { return type(record) == 'object' && type(record.id) == 'string' && record.state == 'queued'; }
function sync(path) { return system([ '/usr/bin/sync', '--', path ]) == 0; }
let a = { id: '0123456789abcdef0123456789abcdef', state: 'queued' };
let b = { id: '1123456789abcdef0123456789abcdef', state: 'queued' };
let store = acquire(root, valid, sync);
check(length(store.load()) == 0);
rejects(() => acquire(root, valid, sync));
check(store.save([a]) == 1);
check(store.load()[0].id == a.id);
rejects(() => store.save([a,a]));
rejects(() => store.save([{ id: a.id, state: 'bad' }]));
store.close();
store = acquire(root, valid, sync);
check(store.load()[0].id == a.id);
check(store.save([a,b]) == 2);
store.close();
let failing = acquire(root, valid, (path) => false);
rejects(() => failing.save([b]));
rejects(() => failing.save([a]));
failing.close();
store = acquire(root, valid, sync);
check(length(store.load()) == 2); // Uncommitted pending snapshot must be ignored.
store.close();
failing = acquire(root, valid, (path) => path == root ? false : sync(path));
rejects(() => failing.save([b]));
rejects(() => failing.load());
failing.close();
store = acquire(root, valid, sync);
check(length(store.load()) == 1 && store.load()[0].id == b.id);
store.close();
fs.writefile(root + '/jobs.journal', '{truncated');
rejects(() => acquire(root, valid, sync));
fs.unlink(root + '/jobs.journal');
fs.symlink('/etc/passwd', root + '/jobs.journal');
rejects(() => acquire(root, valid, sync));
fs.unlink(root + '/jobs.journal');
store = acquire(root, valid, sync);
let many = []; for (let i = 0; i < 51; i++) push(many, { id: sprintf('%032x', i), state: 'queued' });
rejects(() => store.save(many));
store.close();
printf('%J\n', { checks, passed: true, actual_fsync_utility: '/usr/bin/sync', simulated_sync_failures: true, device_access: false });
