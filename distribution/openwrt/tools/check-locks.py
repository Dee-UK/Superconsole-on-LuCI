#!/usr/bin/env python3
"""Refuse divergence between distribution pins, the controller CAS and SDK source profile."""
import argparse
import json
from pathlib import Path
import re
import tomllib


def verify(root, tree=None):
    base = root / 'distribution/openwrt'
    source = json.loads((base / 'source-lock.json').read_text())
    feeds = json.loads((base / 'feeds-lock.json').read_text())
    catalogue = json.loads((root / 'build-platform/catalogue.json').read_text())['entries']
    profile = tomllib.loads((base / 'openwrt-25.12.6/openwrt-25.12.6.toml').read_text())
    def require(condition, message):
        if not condition:
            raise ValueError(message)
    require(source['schema'] == feeds['schema'] == 1, 'unknown lock schema')
    require(feeds['source_commit'] == source['commit'], 'feed/source mismatch')
    require(feeds['archive'] == source['artifacts']['tree'], 'feed archive mismatch')
    env = profile['build']['fetch']['env_vars']
    for key, lock in [('OPENWRT_TAG', 'tag'), ('OPENWRT_TAG_OBJECT', 'tag_object'),
                      ('OPENWRT_COMMIT', 'commit'), ('OPENWRT_REMOTE', 'remote')]:
        require(env[key] == source[lock], 'profile mismatch: ' + key)
    require(env['KEYRING_COMMIT'] == source['keyring']['commit'] and
            env['KEYRING_REMOTE'] == source['keyring']['remote'], 'keyring mismatch')
    require(profile['build']['sdk']['env_vars']['SOURCE_DATE_EPOCH'] ==
            str(source['commit_epoch']), 'SDK epoch mismatch')
    for record in source['artifacts'].values():
        matches = [entry for entry in catalogue if entry['id'] == record['id']]
        require(len(matches) == 1, 'missing or ambiguous CAS identity')
        require(all(matches[0][k] == record[k] for k in ['sha256', 'size']),
                'CAS content drift: ' + record['id'])
        require(re.fullmatch('[0-9a-f]{64}', record['sha256']) and record['size'] > 0,
                'invalid CAS digest or size')
    names = [f['name'] for f in feeds['feeds']]
    require(len(names) == len(set(names)) and bool(names), 'duplicate or empty feeds')
    for feed in feeds['feeds']:
        require(re.fullmatch('[a-z][a-z0-9_-]*', feed['name']) and
                re.fullmatch('[0-9a-f]{40}', feed['commit']) and
                feed['url'].startswith('https://'), 'invalid feed pin')
    if tree is not None:
        expected = {f['name']: (f['url'], f['commit']) for f in feeds['feeds']}
        actual = {}
        for line in (tree / 'feeds.conf.default').read_text().splitlines():
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            fields = line.split()
            require(len(fields) == 3 and fields[0] in ('src-git', 'src-git-full'), 'unexpected feed syntax')
            name, url = fields[1:]
            require(name not in actual and '^' in url, 'unlocked or duplicate source feed')
            remote, commit = url.rsplit('^', 1)
            actual[name] = (remote, commit)
        require(actual == expected, 'source feed inventory differs')
    return {'source_commit': source['commit'], 'feeds': len(names),
            'CAS_pins': len(source['artifacts']), 'source_feed_file_checked': tree is not None,
            'artifact_bytes_verified': False, 'E5_target_qualified': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument('--tree', type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.root, args.tree), indent=2))
