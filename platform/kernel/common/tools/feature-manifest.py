#!/usr/bin/env python3
"""Resolve declarative hardware features from an effective config and exact module cohort."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy

BASE = Path(__file__).resolve().parents[1]/'features'

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def profile_catalogue(profile, explicit=None):
    """A new profile may pin its catalogue without changing frozen profiles."""
    declared = profile.get('catalogue')
    if declared is None:
        return explicit or BASE/'catalogue.json'
    if (not isinstance(declared, dict) or set(declared) != {'file', 'sha256'}
            or not isinstance(declared['file'], str)
            or not re.fullmatch(r'catalogue(?:-v[1-9][0-9]*)?\.json', declared['file'])
            or not isinstance(declared['sha256'], str)
            or not re.fullmatch(r'[0-9a-f]{64}', declared['sha256'])):
        raise ValueError('invalid declared feature catalogue')
    chosen = explicit or BASE/declared['file']
    if sha(chosen) != declared['sha256']:
        raise ValueError('declared feature catalogue identity differs')
    return chosen

def choose_implementation(spec, choice, soc):
    """Select an explicit provider; an unselected feature checks every provider."""
    implementation = spec['implementations'].get(soc)
    if implementation is None or 'alternatives' not in implementation:
        return implementation, {}
    alternatives = implementation['alternatives']
    if not alternatives: raise ValueError('empty implementation alternatives')
    selected = choice.get('implementation')
    description = {'implementation': selected,
        'available-implementations': sorted(alternatives),
        'preferred-implementation': spec.get('preferred-implementation')}
    if choice['selection'] in ('not-selected', 'unsupported'):
        if selected is not None: raise ValueError('unselected feature names an implementation')
        # Do not hide a compiled provider by checking only a preferred inactive one.
        components = {}
        for candidate in alternatives.values():
            for component in candidate['components']:
                symbol = component['symbol']
                if symbol in components and components[symbol] != component:
                    raise ValueError('conflicting component definitions')
                components[symbol] = component
        return {'components': list(components.values()), 'firmware': [],
            'firmware-inventory-complete': True}, description
    if selected not in alternatives: raise ValueError('explicit supported implementation required')
    return alternatives[selected], description

def overlay_profile(profile, overlay):
    if overlay.get('schema') != 1 or set(overlay) - {'schema','base-profile-sha256','features','board-contracts'}:
        raise ValueError('invalid feature profile overlay')
    # Only feature selections and their declared board contracts change.
    # Device/SoC identity and unrelated unit-data contracts are inherited.
    import copy
    result = copy.deepcopy(profile)
    for name, choice in overlay.get('features', {}).items():
        if name not in result['features']: raise ValueError('unknown overlay feature')
        result['features'][name].update(choice)
    for name, contract in overlay.get('board-contracts', {}).items():
        if name not in result.get('board-contracts', {}): raise ValueError('unknown board contract')
        if name != 'ethernet-switching': raise ValueError('overlay cannot change unrelated board contracts')
        result['board-contracts'][name] = contract
    return result

def resolve(catalogue, profile, config, cohort):
    if set(profile['features']) != set(catalogue['features']):
        raise ValueError('profile must explicitly select every catalogue feature')
    modules={row['name'].replace('-','_'):row for row in cohort['modules']}
    rows={}
    for name, spec in catalogue['features'].items():
        choice=profile['features'][name];selection=choice['selection']
        if selection not in ('selected','not-selected','unsupported','pending'):
            raise ValueError('unknown feature selection')
        implementation, provider = choose_implementation(spec, choice, profile['soc'])
        if implementation is None:
            if selection!='unsupported':raise ValueError('missing SoC implementation: '+name)
            rows[name]={'selection':selection,'state':'unsupported','components':[],'required-modules':[],'firmware':[],'configuration-requirements-met':False,'firmware-inventory-complete':False,'limitations':['No supported SoC implementation']}
            continue
        if selection=='selected':
            conflicts=[sym for sym in implementation.get('exclusive-config-symbols',[]) if config.get(sym,'n')!='n']
            if conflicts:raise ValueError('competing feature providers: '+str(conflicts))
        components=[];required=set()
        for item in implementation['components']:
            setting=config.get(item['symbol'],'n')
            if setting not in ('y','m','n'):raise ValueError('non-boolean feature symbol')
            state={'y':'built-in','m':'modular','n':'not-selected'}[setting]
            entry={'symbol':item['symbol'],'state':state}
            if setting=='m':
                module=item.get('module')
                if not module or module.replace('-','_') not in modules:
                    raise ValueError('selected feature module absent from cohort: '+item['symbol'])
                entry['module']=module;required.add(module.replace('-','_'))
            components.append(entry)
        selected_symbols=implementation.get('selection-symbols',[r['symbol'] for r in components])
        if not isinstance(selected_symbols,list) or not selected_symbols or any(not isinstance(v,str) or v not in {r['symbol'] for r in components} for v in selected_symbols) or len(set(selected_symbols))!=len(selected_symbols):
            # Unimplemented feature descriptors intentionally have no components.
            if components or 'selection-symbols' in implementation:raise ValueError('invalid feature selection symbols')
        consumer_active=any(r['state']!='not-selected' for r in components if r['symbol'] in selected_symbols)
        # Include transitive module dependencies so packaging needs no source reconstruction.
        pending=list(required)
        while pending:
            for dep in modules[pending.pop()]['depends']:
                dep=dep.replace('-','_')
                if dep not in modules:raise ValueError('missing transitive module: '+dep)
                if dep not in required:required.add(dep);pending.append(dep)
        states={v['state'] for v in components}
        active=states-{'not-selected'}
        state=next(iter(active)) if len(active)==1 else ('built-in-and-modular' if active else 'not-selected')
        if active and 'not-selected' in states:state='partial'
        if not consumer_active:state='not-selected'
        if selection=='unsupported':
            if consumer_active:raise ValueError('unsupported feature is compiled')
            state='unsupported'
        complete=bool(components) and 'not-selected' not in states and not implementation.get('unresolved')
        rows[name]={'selection':selection,'state':state,'components':components,**provider,
            'alpha-required':choice.get('alpha-required',True),
            'alpha-note':choice.get('alpha-note'),
            'userspace-interfaces':implementation.get('userspace-interfaces',[]),
            'exclusive-config-symbols':implementation.get('exclusive-config-symbols',[]),
            'required-modules':[{'name':n,'path':modules[n]['path'],'sha256':modules[n]['sha256']} for n in sorted(required)],
            'firmware':implementation['firmware'],
            'runtime-requirements':implementation.get('runtime-requirements',[]),
            'source-evidence':implementation.get('source-evidence',{}),
            **({'selection-symbols':selected_symbols} if 'selection-symbols' in implementation else {}),
            'firmware-inventory-complete':implementation['firmware-inventory-complete'],
            'configuration-requirements-met':complete if selection=='selected' else not consumer_active and selection=='not-selected',
            'limitations':[v for v in (choice.get('reason'),implementation.get('unresolved')) if v]}
    contracts = json.loads(json.dumps(profile.get('board-contracts', {})))
    if 'wireless-calibration' in contracts:
        module = runpy.run_path(str(BASE.parent/'wireless/calibration.py'))
        calibration = module['validate'](contracts['wireless-calibration'])
        calibration['required-config'] = module['CONFIG']
        calibration['observed-config'] = {key: config.get(key, 'n') for key in module['CONFIG']}
        calibration['configuration-requirements-met'] = calibration['observed-config'] == module['CONFIG']
        module['validate'](calibration, resolved=True)
    return {'schema':3,'device':profile['device'],'soc':profile['soc'],
            'kernel-release':cohort['kernel_release'],'features':rows,
            'board-contracts':contracts,'hardware-qualified':False}

def settings(path):
    values={}
    for line in path.read_text().splitlines():
        match=re.fullmatch(r'(CONFIG_\w+)=(.*)',line)
        if match:
            if match[1] in values:raise ValueError('duplicate config symbol')
            values[match[1]]=match[2]
    return values

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profile',type=Path,required=True)
    p.add_argument('--profile-overlay',type=Path)
    p.add_argument('--catalogue',type=Path)
    p.add_argument('--config',type=Path,required=True)
    p.add_argument('--cohort',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('output already exists')
    profile=json.loads(a.profile.read_text())
    cat=profile_catalogue(profile, a.catalogue)
    if a.profile_overlay:
        overlay=json.loads(a.profile_overlay.read_text())
        if overlay.get('base-profile-sha256') != sha(a.profile): raise ValueError('profile overlay base identity differs')
        profile=overlay_profile(profile, overlay)
    report=resolve(json.loads(cat.read_text()),profile,settings(a.config),json.loads(a.cohort.read_text()))
    report.update({'catalogue-sha256':sha(cat),'profile-sha256':sha(a.profile),'config-sha256':sha(a.config),'module-cohort-sha256':sha(a.cohort)})
    if a.profile_overlay:report['profile-overlay-sha256']=sha(a.profile_overlay)
    a.output.write_text(json.dumps(report,indent=2)+'\n')
