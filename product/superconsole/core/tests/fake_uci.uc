// Test double for the native uci module: one JSON document per configuration directory
// ({package: {section: {'.type': type, option: value}}}). Enough of the cursor API for core.
import * as fs from 'fs';

function load(dir) {
	let raw = fs.readfile(`${dir}/uci-state.json`);
	return raw ? json(raw) : {};
}

return {
	cursor: function(dir) {
		let db = load(dir);
		let section = (p, s) => (db[p] ?? {})[s];
		return {
			get: function(p, s, o) {
				let x = section(p, s);
				if (!x) return null;
				return o == null ? x['.type'] : x[o];
			},
			get_all: (p, s) => section(p, s),
			set: function(p, s, o, v) {
				if (!db[p]) db[p] = {};
				if (v == null) {
					if (!db[p][s]) db[p][s] = {};
					db[p][s]['.type'] = o;
				} else {
					if (!db[p][s]) return false;
					db[p][s][o] = v;
				}
				return true;
			},
			delete: function(p, s, o) {
				let x = section(p, s);
				if (x && o != null) delete x[o];
				else if (x) delete db[p][s];
				return true;
			},
			foreach: function(p, t, cb) {
				for (let n, x in db[p] ?? {}) {
					if (x['.type'] != t) continue;
					let copy = { '.name': n };
					for (let k, v in x) copy[k] = v;
					cb(copy);
				}
				return true;
			},
			commit: function(p) {
				let now = load(dir);
				now[p] = db[p] ?? {};
				return fs.writefile(`${dir}/uci-state.json`, sprintf('%J', now)) != null;
			}
		};
	}
};
