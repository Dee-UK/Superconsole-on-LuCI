#!/usr/bin/env python3
"""Bind the frozen Alpha firmware dependency inventory to exact prepared sources."""
import argparse
import hashlib
import json
from pathlib import Path
import re

def sha(data):
    return hashlib.sha256(data).hexdigest()

def qualify_scopes(tree, lock):
    scopes = {}
    for feature, expected in lock['features'].items():
        suffixes = expected.get('source-suffixes', ['.c','.h','.S'])
        if (not isinstance(suffixes,list)
                or any(not isinstance(v,str) or not re.fullmatch(r'\.[A-Za-z][A-Za-z0-9_]*',v) for v in suffixes)
                or not {'.c','.h','.S'} <= set(suffixes) or len(set(suffixes)) != len(suffixes)):
            raise ValueError('invalid firmware inventory source formats')
        files = {}; references = []
        for folder in expected['source-scopes']:
            if (not isinstance(folder,str) or not folder or Path(folder).is_absolute()
                    or '..' in Path(folder).parts):
                raise ValueError('invalid relative firmware source scope')
            parts=Path(folder).parts
            if any((tree/Path(*parts[:i])).is_symlink() for i in range(1,len(parts)+1)):
                raise ValueError('firmware source scope symlink')
            scope = tree/folder
            candidates = [scope] if scope.is_file() else sorted(scope.rglob('*'))
            for path in candidates:
                if path.is_file() and path.suffix in suffixes:
                    if path.is_symlink(): raise ValueError('firmware source symlink')
                    raw = path.read_bytes(); name = str(path.relative_to(tree))
                    files[name] = sha(raw)
                    references += [name+':'+t.decode() for t in
                                   re.findall(rb'\b(?:request_firmware\w*|firmware_request\w*)\b', raw)]
        digest = sha(json.dumps(files, sort_keys=True, separators=(',', ':')).encode())
        if (not files or len(files) != expected['source-count'] or
                digest != expected['inventory-sha256'] or references):
            raise ValueError('firmware source inventory differs: '+feature)
        scopes[feature] = {**expected, 'firmware': [], 'complete': True}
    return scopes

def qualify(tree, profile, lock, artifacts):
    if lock.get('version') != 1 or lock.get('soc') != profile['soc']:
        raise ValueError('firmware closure source family differs')
    scopes = qualify_scopes(tree, lock)
    wireless = profile['board-contracts']['wireless-firmware']
    if wireless['selected-driver-variant'] != 'mt7915' or wireless['calibration']['native-eeprom-bytes'] != 3584:
        raise ValueError('unqualified wireless variant')
    calibration_lock = json.loads((Path(__file__).resolve().parents[1]/'wireless/source.lock.json').read_text())
    catalogue = json.loads((Path(__file__).resolve().parents[1]/'features/catalogue.json').read_text())
    original = catalogue['features']['wireless-mt7915']['implementations'][profile['soc']]['source-evidence']['files']
    reviewed = {**original, **{name: row['after'] for name, row in calibration_lock['sources'][profile['soc']].items()}}
    if 'wireless-source' in lock:
        # Another kernel release: the same files, reviewed at that release.
        if set(lock['wireless-source']) != set(reviewed):
            raise ValueError('wireless source review covers different files')
        reviewed = lock['wireless-source']
    for name, digest in reviewed.items():
        if sha((tree/name).read_bytes()) != digest:
            raise ValueError('wireless firmware request source differs')
    config = (artifacts/'kernel.config').read_text().splitlines()
    for symbol in ('CFG80211_REQUIRE_SIGNED_REGDB', 'CFG80211_USE_KERNEL_REGDB_KEYS'):
        if 'CONFIG_'+symbol+'=y' not in config:
            raise ValueError('regulatory trust policy differs')
    for name in ('regdb-certificates.json', 'regdb-wens.der', 'regdb-sforshee.der'):
        if not (artifacts/name).is_file(): raise ValueError('missing actual regulatory trust export')
    scopes['wireless-stack'] = {'firmware': wireless['regulatory-files'], 'complete': True,
                               'trust-receipt': 'regdb-certificates.json'}
    scopes['wireless-mt7915'] = {'firmware': wireless['files'], 'complete': True,
        'per-unit-calibration-contract': 'board-contracts.wireless-calibration',
        'conditional-variants': 'MT7916 firmware/default EEPROM are not selected by this MT7915 runtime-calibration profile',
        'precal-condition': 'First Alpha consumer rejects nonzero precal flag; no unprovided precal data may be substituted'}
    return {'version': 1, 'soc': profile['soc'], 'scope': 'Dependency inventory, not installed userspace or hardware acceptance',
            'config-sha256': sha((artifacts/'kernel.config').read_bytes()),
            'module-cohort-sha256': sha((artifacts/'module-cohort.json').read_bytes()),
            'features': scopes, 'hardware-qualified': False}

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('tree', 'profile', 'lock', 'artifacts', 'output'):
        p.add_argument('--'+name, type=Path, required=True)
    a = p.parse_args()
    if a.output.exists(): raise ValueError('firmware inventory receipt exists')
    result = qualify(a.tree, json.loads(a.profile.read_text()), json.loads(a.lock.read_text()), a.artifacts)
    result.update({'profile-sha256': sha(a.profile.read_bytes()), 'lock-sha256': sha(a.lock.read_bytes())})
    a.output.write_text(json.dumps(result, indent=2)+'\n')
