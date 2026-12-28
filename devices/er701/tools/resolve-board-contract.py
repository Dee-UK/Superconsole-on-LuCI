#!/usr/bin/env python3
"""Resolve the ER701 board intent against the private stock DT into a v3 board contract.

Offline only: reads a private DTB (and optionally the private boot_a image for its
Android v2 header fields), writes one JSON contract, and prints a shareable summary.
No device I/O, no flashing, no firmware assembly. The emitted contract holds only
board property values (no MAC, serial or calibration data); the resolver re-checks
that with the repository's own board-contract validator before writing.

    py -I devices/er701/tools/resolve-board-contract.py \
        --dtb private-dtbs/boot_a-fdt0.dtb \
        --intent devices/er701/board/er701-board-intent.json \
        --out er701-board.contract.json [--boot-a private/part-boot_a.img]
"""
import argparse
import fnmatch
import hashlib
import json
import runpy
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TOOLS = REPO / 'platform/kernel/common/tools'
properties = runpy.run_path(str(TOOLS / 'fdt.py'))['properties']
validator = runpy.run_path(str(TOOLS / 'prepare-board-dt.py'), run_name='sc_board_dt')['expected']

FAIL = []


def fail(msg):
    FAIL.append(msg)


def u32s(v):
    return list(struct.unpack('>%dI' % (len(v) // 4), v)) if len(v) % 4 == 0 else None


def cells(tree, node, name, default):
    v = tree.get(node, {}).get(name)
    return struct.unpack('>I', v)[0] if v and len(v) == 4 else default


def parent(node):
    return node.rsplit('/', 1)[0] or '/'


class Resolver:
    def __init__(self, tree, intent):
        self.tree, self.intent = tree, intent
        self.byphandle = {}
        for node, props in tree.items():
            for key in ('phandle', 'linux,phandle'):
                if key in props and len(props[key]) == 4:
                    self.byphandle[struct.unpack('>I', props[key])[0]] = node
        self.next_phandle = max(self.byphandle, default=0) + 1
        self.new_phandles = {}
        self.sel = {}
        for name, spec in intent['selectors'].items():
            self.sel[name] = self.select(name, spec)

    def select(self, name, spec):
        if isinstance(spec, str):
            if spec not in self.tree:
                fail('selector %s: node %s absent' % (name, spec))
            return spec
        if 'phandle-from' in spec:
            node, prop = spec['phandle-from']
            v = self.tree.get(node, {}).get(prop)
            target = self.byphandle.get(struct.unpack('>I', v)[0]) if v and len(v) == 4 else None
            if not target:
                fail('selector %s: %s %s is not a single resolvable phandle' % (name, node, prop))
            return target or '/unresolved-' + name
        if 'gpio-controller-from' in spec:
            # First cell of an existing GPIO specifier names the controller by phandle.
            node, prop = spec['gpio-controller-from']
            v = self.tree.get(node, {}).get(prop)
            target = self.byphandle.get(struct.unpack('>I', v[:4])[0]) if v and len(v) >= 4 else None
            if not target or 'gpio-controller' not in self.tree.get(target, {}):
                fail('selector %s: %s %s does not reference a gpio-controller' % (name, node, prop))
                return '/unresolved-' + name
            return target
        if 'gpio-controller-compatible' in spec:
            want = spec['gpio-controller-compatible'].encode()
            hits = [n for n, p in self.tree.items()
                    if want in p.get('compatible', b'').split(b'\0') and 'gpio-controller' in p]
            if len(hits) != 1:
                fail('selector %s: %d gpio controllers match %s' % (name, len(hits), spec['gpio-controller-compatible']))
                return '/unresolved-' + name
            return hits[0]
        fail('selector %s: unknown form' % name)
        return '/unresolved-' + name

    def node(self, text):
        if text.startswith('$'):
            head, _, rest = text[1:].partition('/')
            base = self.sel[head]
            return base + '/' + rest if rest else base
        return text

    def phandle_of(self, node):
        if node in self.new_phandles:
            return self.new_phandles[node]
        existing = self.tree.get(node, {}).get('phandle')
        if existing:
            return struct.unpack('>I', existing)[0]
        self.new_phandles[node] = self.next_phandle
        self.next_phandle += 1
        return self.new_phandles[node]

    def gpio(self, ctrl, pin, polarity):
        ctrl = self.node(ctrl)
        n = cells(self.tree, ctrl, '#gpio-cells', None)
        if n != 2:
            fail('%s #gpio-cells is %r; resolver encodes only 2-cell GPIO specifiers' % (ctrl, n))
        flags = {'active-high': 0, 'active-low': 1}[polarity]
        return struct.pack('>III', self.phandle_of(ctrl), pin, flags)

    def encode(self, value, owner=None):
        if 'strings' in value:
            return b''.join(s.encode() + b'\0' for s in value['strings'])
        if 'u32' in value:
            return struct.pack('>%dI' % len(value['u32']), *value['u32'])
        if value.get('empty'):
            return b''
        if 'phandle-of' in value:
            return struct.pack('>I', self.phandle_of(self.node(value['phandle-of'])))
        if 'gpio' in value:
            return self.gpio(*value['gpio'])
        if value.get('new-phandle'):
            return struct.pack('>I', self.phandle_of(owner))
        raise ValueError('unknown value form %r' % value)

    def check(self, node, prop, rule, raw):
        kind, _, arg = rule.partition(':')
        if kind == 'two-entries':
            per = (cells(self.tree, parent(node), '#address-cells', 2)
                   + cells(self.tree, parent(node), '#size-cells', 1)) * 4
            count = len(raw) // per if per and len(raw) % per == 0 else None
            if count != 2:
                fail('%s %s has %r entries; integrated.1 MT6990 MMC needs exactly 2 (TOP resource)' % (node, prop, count))
            return 'entries=%r' % count
        if kind == 'gpio':
            ctrl, pin, pol = arg.split(':')
            want = self.gpio(ctrl, int(pin), pol)
            if raw != want:
                fail('%s %s is %s, intent expects %s' % (node, prop, raw.hex(), want.hex()))
            return 'gpio matches'
        if kind == 'string':
            if raw != arg.encode() + b'\0':
                fail('%s %s is %r, intent expects %r' % (node, prop, raw, arg))
            return 'string matches'
        raise ValueError('unknown check ' + rule)


def boot_header(path):
    img = Path(path).read_bytes()[:4096]
    if img[:8] != b'ANDROID!' or struct.unpack_from('<I', img, 40)[0] != 2:
        return {'error': 'not an Android boot image header v2'}
    k_addr, r_addr, s_addr, tags, page, _, osv = struct.unpack_from('<IxxxxIxxxxIIIII', img, 12)
    dtb_addr = struct.unpack_from('<Q', img, 1652)[0]
    return {'board': img[48:64].split(b'\0')[0].decode('ascii', 'replace'),
            'cmdline': img[64:576].split(b'\0')[0].decode('ascii', 'replace'),
            'extra-cmdline-bytes': len(img[608:1632].split(b'\0')[0]),
            'os_version': hex(osv), 'page': page,
            'addresses': {'kernel': hex(k_addr), 'ramdisk': hex(r_addr), 'second': hex(s_addr),
                          'tags': hex(tags), 'dtb': hex(dtb_addr)}}


def phandle_map(tree):
    out = {}
    for node, props in tree.items():
        for key in ('phandle', 'linux,phandle'):
            v = props.get(key)
            if v and len(v) == 4:
                out[struct.unpack('>I', v)[0]] = node
    return out


def adopt_from_reference(a, intent, tree, require, delete, sets, seen, notes):
    """Make selected stock properties equal to the reference (heritage) DT.

    Every overwritten or deleted stock value is pinned; phandle words in adopted values must
    name the same node path in both trees; child nodes are compared but never copied."""
    rows = intent.get('adopt-from-reference', [])
    if not rows:
        return []
    if not a.reference:
        fail('intent has adopt-from-reference rows but no --reference DTB was given')
        return []
    ref_raw = a.reference.read_bytes()
    ref_digest = hashlib.sha256(ref_raw).hexdigest()
    if ref_digest != intent.get('reference-sha256'):
        fail('reference DTB sha256 %s does not match intent %s' % (ref_digest, intent.get('reference-sha256')))
        return []
    ref = properties(ref_raw)
    stock_ph, ref_ph = phandle_map(tree), phandle_map(ref)
    moved = sorted(p for p in set(stock_ph) & set(ref_ph) if stock_ph[p] != ref_ph[p])
    report = ['reference\t%s\t%d nodes\tshared phandles %d, remapped %d' % (
        ref_digest, len(ref), len(set(stock_ph) & set(ref_ph)), len(moved))]
    set_index = {(x['node'], x['property']) for x in sets}
    for row in rows:
        pattern, wanted = row['node'], row['properties']
        s_nodes = sorted(n for n in tree if fnmatch.fnmatchcase(n, pattern))
        r_nodes = sorted(n for n in ref if fnmatch.fnmatchcase(n, pattern))
        if s_nodes != r_nodes or not s_nodes:
            fail('adopt %s: node sets differ or empty (stock %d, reference %d)' % (pattern, len(s_nodes), len(r_nodes)))
            continue
        for node in s_nodes:
            sp, rp = tree[node], ref[node]
            names = sorted(n for n in set(sp) | set(rp)
                           if n not in ('phandle', 'linux,phandle') and any(fnmatch.fnmatchcase(n, w) for w in wanted))
            if sp.get('phandle') != rp.get('phandle'):
                fail('adopt %s: phandle differs between stock and reference' % node)
            for name in names:
                sv, rv = sp.get(name), rp.get(name)
                if sv == rv:
                    continue
                if (node, name) in set_index:
                    fail('adopt %s %s collides with an intent set row' % (node, name))
                    continue
                if rv is not None and len(rv) % 4 == 0:
                    for word in struct.unpack('>%dI' % (len(rv) // 4), rv):
                        if word in ref_ph and (word not in stock_ph or stock_ph[word] != ref_ph[word]):
                            fail('adopt %s %s: phandle 0x%x is %s in reference but %s in stock' % (
                                node, name, word, ref_ph[word], stock_ph.get(word, 'absent')))
                if sv is not None and (node, name) not in seen:
                    require.append({'node': node, 'property': name, 'value-hex': sv.hex()})
                    seen.add((node, name))
                if rv is None:
                    delete.append({'node': node, 'property': name})
                    report.append('adopt-delete\t%s\t%s' % (node, name))
                else:
                    sets.append({'node': node, 'property': name, 'value-hex': rv.hex()})
                    report.append('adopt-set\t%s\t%s\t%d bytes%s' % (node, name, len(rv), '' if sv is not None else ' (new)'))
            s_kids = sorted(n for n in tree if n.startswith(node + '/') and n.count('/') == node.count('/') + 1)
            r_kids = sorted(n for n in ref if n.startswith(node + '/') and n.count('/') == node.count('/') + 1)
            if s_kids != r_kids:
                report.append('child-nodes-differ\t%s\tstock-only %s\treference-only %s' % (
                    node, sorted(set(s_kids) - set(r_kids)), sorted(set(r_kids) - set(s_kids))))
    # Remaining differences in the adopted nodes that the intent leaves as stock, for review.
    for row in rows:
        for node in sorted(n for n in tree if fnmatch.fnmatchcase(n, row['node'])):
            if node not in ref:
                continue
            for name in sorted(set(tree[node]) | set(ref[node])):
                if any(fnmatch.fnmatchcase(name, w) for w in row['properties']) or name in ('phandle', 'linux,phandle'):
                    continue
                if tree[node].get(name) != ref[node].get(name):
                    report.append('left-as-stock\t%s\t%s' % (node, name))
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dtb', type=Path, required=True)
    ap.add_argument('--intent', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--boot-a', type=Path)
    ap.add_argument('--reference', type=Path, help='heritage DTB for adopt-from-reference rows (pinned by intent reference-sha256)')
    a = ap.parse_args()
    if a.out.exists():
        sys.exit('refusing to overwrite ' + str(a.out))
    raw = a.dtb.read_bytes()
    intent = json.loads(a.intent.read_text())
    digest = hashlib.sha256(raw).hexdigest()
    if digest != intent['input-sha256']:
        sys.exit('DTB sha256 %s does not match intent input %s' % (digest, intent['input-sha256']))
    tree = properties(raw)
    r = Resolver(tree, intent)
    notes, require, seen = [], [], set()
    for row in intent['require']:
        node = r.node(row['node'])
        v = tree.get(node, {}).get(row['property'])
        if v is None:
            fail('required %s %s absent' % (node, row['property']))
            continue
        note = r.check(node, row['property'], row['check'], v) if 'check' in row else 'present'
        notes.append('require %s %s (%d bytes) %s' % (node, row['property'], len(v), note))
        require.append({'node': node, 'property': row['property'], 'value-hex': v.hex()})
        seen.add((node, row['property']))
    delete = []
    for row in intent['delete']:
        node = r.node(row['node'])
        if (node, row['property']) not in seen:
            fail('delete %s %s is not also required' % (node, row['property']))
        delete.append({'node': node, 'property': row['property']})
    creates = []
    for row in intent['create-nodes']:
        node = r.node(row['node'])
        if node in tree:
            fail('create %s already exists' % node)
        creates.append({'node': node, 'properties': [
            {'property': p['property'], 'value-hex': r.encode(p['value'], node).hex()} for p in row['properties']]})
    sets = [{'node': r.node(row['node']), 'property': row['property'],
             'value-hex': r.encode(row['value']).hex()} for row in intent['set']]
    for row in sets:
        old = tree.get(row['node'], {}).get(row['property'])
        if old is not None and (row['node'], row['property']) not in seen:
            # Pin every overwritten stock value so the contract refuses any other input.
            require.append({'node': row['node'], 'property': row['property'], 'value-hex': old.hex()})
            seen.add((row['node'], row['property']))
            notes.append('require %s %s (%d bytes) pinned because the intent overwrites it' % (row['node'], row['property'], len(old)))
    adopt_report = adopt_from_reference(a, intent, tree, require, delete, sets, seen, notes)
    contract = {'version': 3, 'input-sha256': digest, 'require': require, 'delete': delete,
                'set': sets, 'forbid-embedded-unit-identity': True, 'create-nodes': creates}
    try:
        validator(raw, contract)
    except ValueError as e:
        fail('repository board-contract validator: %s' % e)
    print('input\t%s\t%d bytes\t%d nodes' % (digest, len(raw), len(tree)))
    for k, v in r.sel.items():
        print('selector\t%s\t%s' % (k, v))
    for k, v in r.new_phandles.items():
        print('new-phandle\t%s\t0x%x' % (k, v))
    for n in notes:
        print(n)
    for line in adopt_report:
        print(line)
    if a.boot_a:
        print('boot_a-header\t' + json.dumps(boot_header(a.boot_a), sort_keys=True))
    if FAIL:
        for f in FAIL:
            print('FAIL\t' + f)
        sys.exit('no contract written: %d finding(s)' % len(FAIL))
    text = json.dumps(contract, indent=1) + '\n'
    a.out.write_bytes(text.encode())  # exact bytes on every OS (no CRLF translation)
    print('contract\t%s\tsha256 %s' % (a.out, hashlib.sha256(text.encode()).hexdigest()))
    print('RESULT\tPASS (board property values only; not firmware-ready or hardware-qualified)')


if __name__ == '__main__':
    main()
