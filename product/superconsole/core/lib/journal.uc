// Durable bounded snapshot journal for the single ADR-0012 registry.
// Caller owns record validation and dispatch; no command is executed by this store.
import * as fs from 'fs';
const limit = 1048576;
function require(ok, message) { if (!ok) die(`Job journal: ${message}`); }
function regular(path) {
	let st = fs.lstat(path);
	require(st != null && st.type == 'file', 'non-regular or unreadable file');
	return st;
}
function exists(root, name) {
	let names = fs.lsdir(root);
	require(type(names) == 'array', 'cannot list state directory');
	return index(names, name) >= 0;
}

// sync_file is an internal dependency injection point for fault qualification.
// Production uses coreutils-sync, not BusyBox's whole-filesystem sync fallback.
export function acquire(root, validate, sync_file) {
	require(type(validate) == 'function', 'record validator required');
	require(fs.lstat(root)?.type == 'directory', 'state directory required');
	let lockpath = root + '/jobs.lock', path = root + '/jobs.journal', pending = root + '/jobs.next';
	if (exists(root, 'jobs.lock')) regular(lockpath);
	let lock = fs.open(lockpath, 'ae', 0600);
	require(lock != null, 'cannot open registry lock');
	if (!lock.lock('xn')) { lock.close(); die('Job journal: another registry holds the lock'); }
	let closed = false, poisoned = false, revision = 0;
	let sync = sync_file ?? ((file) => system([ '/usr/libexec/sync-coreutils', '--', file ]) == 0);
	function available() { require(!closed && !poisoned, 'store closed or durability uncertain'); }
	function checked(records) {
		require(type(records) == 'array' && length(records) <= 50, 'at most 50 jobs');
		let ids = {};
		for (let record in records) {
			require(validate(record) == true, 'invalid record');
			require(type(record.id) == 'string' && match(record.id, /^[0-9a-f]{32}$/), 'invalid identity');
			require(ids[record.id] == null, 'duplicate identity'); ids[record.id] = true;
		}
	}
	let store = {
		load: function() {
			available();
			if (!exists(root, 'jobs.journal')) return [];
			require(regular(path).size <= limit, 'journal too large');
			let doc = json(fs.readfile(path));
			require(type(doc) == 'object' && doc.schema == 1 && type(doc.revision) == 'int' && doc.revision >= 1, 'invalid envelope');
			checked(doc.records); revision = doc.revision;
			return doc.records;
		},
		save: function(records) {
			available(); checked(records);
			let data = sprintf('%J\n', { schema: 1, revision: revision + 1, records });
			require(length(data) <= limit, 'journal too large');
			if (exists(root, 'jobs.next')) regular(pending);
			if (exists(root, 'jobs.journal')) regular(path);
			let file = fs.open(pending, 'we', 0600);
			require(file != null, 'cannot create next snapshot');
			try {
				require(file.write(data) == length(data) && file.flush() == true, 'snapshot write failed');
				require(file.close() == true, 'snapshot close failed'); file = null;
				require(sync(pending) == true, 'snapshot fsync failed');
				require(fs.rename(pending, path) == true, 'atomic replacement failed');
				require(sync(root) == true, 'directory fsync failed');
				revision++;
			}
			catch (e) { if (file != null) file.close(); poisoned = true; die(e); }
			return revision;
		},
		close: function() { if (!closed) { lock.close(); closed = true; } }
	};
	// Validate persistent state before returning a usable store; corrupt state
	// never becomes an empty queue and a stale pending snapshot is never replayed.
	try { store.load(); }
	catch (e) { store.close(); die(e); }
	return store;
};
