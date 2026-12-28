#!/usr/bin/env python3
"""Compile real nft consumers through explicit field views, without a module envelope."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import shlex
import struct

BASE = Path(__file__).resolve().parent
CORE = runpy.run_path(str(BASE/'compile-reference.py'))
PREPARE = runpy.run_path(str(BASE/'prepare-device.py'))
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def load_offset(text, opcode, scale, expected):
    if len(text) % 4:
        raise ValueError('unaligned ARM64 probe text')
    words = struct.unpack('<'+'I'*(len(text)//4), text)
    # The getter returns its x0 input's field in w0/x0. A coincidental load
    # through another register is not a witness for this accessor.
    return any(w & 0xffc00000 == opcode and w & 31 == 0 and
               (w >> 5) & 31 == 0 and ((w >> 10) & 4095)*scale == expected for w in words)


def core_members(command, required):
    line = command.splitlines()[0]
    if not line.startswith('cmd_net/netfilter/nf_tables.o := '):
        raise ValueError('wrong Kbuild core aggregate record')
    args = shlex.split(line.split(' := ', 1)[1])
    if args.count('-o') != 1 or '-r' not in args or args[args.index('-o')+1] != 'net/netfilter/nf_tables.o':
        raise ValueError('wrong native partial-link target')
    members = args[args.index('-o')+2:]
    if len(set(members)) != len(members) or not set(required) <= set(members):
        raise ValueError('real type/owner consumers missing from nft core')
    return members


def compile_views(k, out, image, provider, core_reference, jobs=2, source_lock=None, with_sets=False):
    out.mkdir(parents=True, exist_ok=False)
    source_lock = source_lock or BASE/'device-source.lock.json'
    lock = json.loads(source_lock.read_text())
    if with_sets and not lock.get('input-stage'):
        raise ValueError('combined sets require a completely pinned preceding source stage')
    if sha((BASE/'namespace-source.lock.json').read_bytes()) != lock['namespace-source-lock-sha256']:
        raise ValueError('different namespace source stage')
    # Verify the accepted compiler reference before changing its source.
    baseline = json.loads(core_reference.read_text())
    if (baseline['new-module-admission'] is not False or baseline['module-envelope-produced'] is not False
            or baseline['core-object-sha256'] != sha((core_reference.parent/'nf_tables.reference.o').read_bytes())
            or baseline['kernel-image-sha256'] != sha(image.read_bytes())):
        raise ValueError('wrong native namespace compiler reference')
    receipt = PREPARE['prepare'](k, lock)
    (out/'device-source.json').write_text(json.dumps(receipt, indent=2)+'\n')
    make = ['make', '-C', str(k), 'ARCH=arm64', 'HOSTCC=cc', 'CC=cc', 'LD=ld']
    # Compile actual consumers; this neither selects a new installed kernel nor
    # manufactures the retained host's unknown generated metadata.
    names = sorted(lock['files'])
    targets = [str(Path(n).with_suffix('.o')) for n in names]
    candidates = {}
    exports = CORE['EXPORTS']['exports']((core_reference.parent/'nf_tables.reference.o').read_bytes())
    pin = json.loads((BASE.parent/'nft-reference.lock.json').read_text())['provider']
    if sha(provider.read_bytes()) != pin['sha256']:
        raise ValueError('retained provider reference differs')
    nfnl = CORE['EXPORTS']['exports'](provider.read_bytes())
    for profile, flags in [('retained', ['SC_NFT_STOCK_54_REFERENCE', 'SC_NFT_UKL_54_OFFLINE']),
                           ('native', ['SC_NFT_NATIVE_REFERENCE'])]:
        options = 'KCFLAGS='+' '.join('-D'+f for f in flags)
        log = out/(profile+'-consumers.log')
        # Link the complete real core under each profile too. Component objects
        # legitimately import nonexported definitions from other core members;
        # those are not missing retained-host API providers.
        build = ['net/netfilter/nf_tables.o', 'net/netfilter/nft_meta.o']
        if with_sets: build.append('net/netfilter/nf_tables_set.o')
        CORE['run'](make+['-j'+str(jobs), options, *build], log)
        if any(x in log.read_text() for x in [': warning:', ': error:', ': fatal error:']):
            raise ValueError('device consumer compiler diagnostics')
        objects = {}
        for name in targets:
            raw = (k/name).read_bytes()
            dst = out/(profile+'-'+Path(name).name)
            dst.write_bytes(raw)
            objects[name] = {'sha256': sha(raw), 'imports': CORE['imports'](raw)}
        aggregate = out/(profile+'-nf_tables.reference.o')
        CORE['run'](['ld', '-r', '-T', 'scripts/module-common.lds', '-T',
                     'arch/arm64/kernel/module.lds', 'net/netfilter/nf_tables.o',
                     '-o', str(aggregate)], out/(profile+'-aggregate.log'), cwd=k)
        current_exports = CORE['EXPORTS']['exports'](aggregate.read_bytes())
        if set(current_exports) != set(exports):
            raise ValueError('field views changed the native core export API')
        # In 5.4, nft_meta is a core member, not a separate external module.
        # Require the actual Kbuild link record before treating its direct
        # dependencies as internal. Inspect only the complete core's imports.
        command = (k/'net/netfilter/.nf_tables.o.cmd').read_text()
        members = core_members(command, targets)
        requests = set(CORE['imports'](aggregate.read_bytes()))
        set_object = None
        if with_sets:
            raw_set = (k/'net/netfilter/nf_tables_set.o').read_bytes()
            set_object = sha(raw_set)
            (out/(profile+'-nf_tables_set.reference.o')).write_bytes(raw_set)
            requests.update(CORE['imports'](raw_set))
        requested = sorted(requests)
        kernel = CORE['KERNEL']['inspect'](image.read_bytes(), requested)['selected-api']
        owners = {n: ('retained-kernel' if kernel[n]['status'] == 'native-export-observed' else
                      'stock-nfnetlink' if n in nfnl else 'private-nft-core' if n in current_exports else
                      'module-envelope' if n == '__this_module' else 'not-observed') for n in requested}
        if any(owner == 'not-observed' for owner in owners.values()):
            raise ValueError('unprovided external native core import')
        probe = out/(profile+'-probe'); probe.mkdir()
        shutil.copyfile(BASE/'device-probe.c', probe/'sc_device_probe.c')
        for name in PREPARE['HEADERS']:
            shutil.copyfile(BASE/name, probe/name)
        (probe/'Makefile').write_text('obj-m := sc_device_probe.o\n')
        CORE['run'](make+['M='+str(probe), options, 'sc_device_probe.o'], out/(profile+'-probe.log'))
        raw = (probe/'sc_device_probe.o').read_bytes()
        (out/(profile+'-device-probe.o')).write_bytes(raw)
        sections = CORE['ELF']['sections'](raw)
        layout = struct.unpack('<4Q', sections['.sc_device_layout'])
        if layout[2:] != (2, 8):
            raise ValueError('device type/owner field widths differ')
        expected = (564, 1248) if profile == 'retained' else layout[:2]
        if not (load_offset(sections['.text'], 0x79400000, 2, expected[0]) and
                load_offset(sections['.text'], 0xf9400000, 8, expected[1])):
            raise ValueError('compiled type/owner getters do not match explicit profile')
        candidates[profile] = {'objects': objects, 'probe-sha256': sha(raw),
                               'complete-core-object-sha256': sha(aggregate.read_bytes()),
                               'complete-core-native-exports': len(current_exports),
                               'set-provider-sha256': set_object,
                               'real-core-members': members,
                               'kbuild-link-command-sha256': sha(command.encode()),
                               'native-layout-type-owner-offsets': list(layout[:2]),
                               'compiled-type-owner-load-offsets': list(expected),
                               'import-providers': owners,
                               'unclosed-imports': [n for n in owners if owners[n] == 'not-observed']}
    negative = {}
    for name, flags in [('neither', ['SC_NFT_STOCK_54_REFERENCE']),
                        ('both', ['SC_NFT_STOCK_54_REFERENCE', 'SC_NFT_UKL_54_OFFLINE', 'SC_NFT_NATIVE_REFERENCE'])]:
        p = out/(name+'-probe'); p.mkdir()
        shutil.copyfile(BASE/'device-probe.c', p/'sc_device_probe.c')
        for header in PREPARE['HEADERS']:
            shutil.copyfile(BASE/header, p/header)
        (p/'Makefile').write_text('obj-m := sc_device_probe.o\n')
        log = out/(name+'-probe.log')
        rc = CORE['run'](make+['M='+str(p), 'KCFLAGS='+' '.join('-D'+f for f in flags), 'sc_device_probe.o'], log, expected=False)
        if rc == 0 or 'Select exactly one explicit device ABI profile' not in log.read_text():
            raise ValueError('explicit device profile refusal failed: '+name)
        negative[name] = 'expected explicit-profile compiler refusal'
    if (k/'arch/arm64/boot/Image').exists():
        raise ValueError('unexpected replacement Image')
    remaining = ['Route/packet/trace/conntrack ABI and vendor-flow lifetime',
                 'Actual generated fw4 rules, envelope and runtime qualification']
    if not with_sets: remaining.insert(0, 'Set/concat and allocation-free finalization stages')
    result = {'version': 2 if with_sets else 1,
              'scope': 'Real upstream5.4 nft core with explicit type/owner views and separately declared source stages',
              'device-source-lock-sha256': sha(source_lock.read_bytes()),
              'bounded-set-source-composed': with_sets,
              'native-namespace-compiler-reference-sha256': sha(core_reference.read_bytes()),
              'kernel-image-sha256': sha(image.read_bytes()), 'profiles': candidates,
              'negative-profile-controls': negative, 'device-type-reads-migrated': 4,
              'device-owner-reads-migrated': 9, 'compiler-warning-count': 0,
              'retained-field-offsets': 'Historical helper fixture evidence; this job compiles but does not execute them',
              'whole-vendor-layout-qualified': False, 'packet-ABI-qualified': False,
              'module-envelope-produced': False, 'new-module-admission': False,
              'kernel-Image-built': False, 'module-loaded': False, 'full-fw4-qualified': False,
              'hardware-accessed': False, 'deployment-authorised': False,
              'remaining': remaining}
    (out/'legacy-nft-device-compiler.json').write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ['source', 'out', 'image', 'provider', 'core-reference']:
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--jobs', type=int, default=2)
    p.add_argument('--source-lock', type=Path)
    p.add_argument('--with-sets', action='store_true')
    a = p.parse_args()
    if not 1 <= a.jobs <= 3:
        raise ValueError('bounded compiler parallelism required')
    compile_views(a.source.resolve(), a.out.resolve(), a.image, a.provider, a.core_reference,
                  a.jobs, a.source_lock, a.with_sets)
