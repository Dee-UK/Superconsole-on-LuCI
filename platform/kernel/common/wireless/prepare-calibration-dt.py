#!/usr/bin/env python3
"""Replace unit-bound DT EEPROM data with explicit native firmware requirements."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile

BASE = Path(__file__).resolve().parent
properties = runpy.run_path(str(BASE.parent/'tools/fdt.py'))['properties']
validate_contract = runpy.run_path(str(BASE/'calibration.py'))['validate']
verify_nodes = runpy.run_path(str(BASE/'calibration.py'))['verify_nodes']
MACS = ('mac-address', 'local-mac-address', 'address')


def expected(before, contract):
    validate_contract(contract)
    result = {path: dict(values) for path, values in before.items()}
    for row in contract['radios']:
        if row['node'] not in result:
            raise ValueError('calibration consumer absent')
        props = result[row['node']]
        names = props.get('nvmem-cell-names', b'').split(b'\0')
        if (contract['property'] in props or 'mediatek,mtd-eeprom' in props or
                b'eeprom' in names or len(props.get('mediatek,eeprom-data', b'')) != row['length']):
            raise ValueError('ambiguous or missing baseline radio calibration')
        del props['mediatek,eeprom-data']
        props[contract['property']] = row['firmware'].encode('ascii')+b'\0'
    for path in contract['remove-mac-addresses-from']:
        if path not in result:
            raise ValueError('address scrub node absent')
        for name in MACS:
            if name in result[path]:
                if len(result[path][name]) != 6:
                    raise ValueError('address property is not a six-byte MAC')
                del result[path][name]
    for path, props in result.items():
        if any(name in props for name in (*MACS, 'serial-number', 'mediatek,eeprom-data')):
            raise ValueError('undeclared embedded identity remains: '+path)
    verify_nodes(result, contract)
    return result


def prepare(dtb, contract, dtc):
    before = properties(dtb)
    wanted = expected(before, contract)
    with tempfile.TemporaryDirectory() as tmp:
        src, original, dest = (Path(tmp)/n for n in ('generic.dts', 'original.dtb', 'generic.dtb'))
        original.write_bytes(dtb)
        subprocess.run([str(dtc), '-q', '-I', 'dtb', '-O', 'dts', '-o', str(src), str(original)], check=True)
        with src.open('a') as stream:
            for row in contract['radios']:
                stream.write('\n&{'+row['node']+'} { /delete-property/ mediatek,eeprom-data; '+
                             contract['property']+' = '+json.dumps(row['firmware'])+'; };\n')
            for path in contract['remove-mac-addresses-from']:
                deletes = ''.join(' /delete-property/ '+key+';' for key in MACS if key in before[path])
                if deletes:
                    stream.write('\n&{'+path+'} {'+deletes+' };\n')
        subprocess.run([str(dtc), '-q', '-I', 'dts', '-O', 'dtb', '-o', str(dest), str(src)], check=True)
        result = dest.read_bytes()
    if properties(result) != wanted:
        raise ValueError('unrelated calibration DT mutation')
    return result


def verify_final(dtb, image, contract, dtb_name, image_name):
    """Validate an already composed final pair without modifying its bytes."""
    validate_contract(contract)
    verify_nodes(properties(dtb),contract)
    unwrap = runpy.run_path(str(BASE.parent/'tools/dt-table.py'))['unwrap']
    if unwrap(image) != dtb: raise ValueError('final calibration DT table payload differs')
    return {'version':1,'input-dtb-sha256':hashlib.sha256(dtb).hexdigest(),
            'contract-sha256':hashlib.sha256(json.dumps(contract,sort_keys=True).encode()).hexdigest(),
            'artifacts':{dtb_name:hashlib.sha256(dtb).hexdigest(),image_name:hashlib.sha256(image).hexdigest()},
            'embedded-unit-addresses-and-radio-eeprom':False,'verification-only':True,
            'semantic-check':'Final radio firmware bindings and unit-data absence verified; other board transformations retain their own provenance',
            'software-integration-complete':False,'hardware-qualified':False,'deployment-authorised':False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('dtb', 'dtimg', 'profile', 'output'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--dtc', type=Path)
    p.add_argument('--verify-final',action='store_true',help='validate the final composed DT/table without transformation or binary output')
    a = p.parse_args()
    if a.output.exists():
        raise ValueError('calibration output exists')
    contract = json.loads(a.profile.read_text())['board-contracts']['wireless-calibration']
    raw = a.dtb.read_bytes(); image = a.dtimg.read_bytes()
    if a.verify_final:
        receipt = verify_final(raw,image,contract,a.dtb.name,a.dtimg.name)
        a.output.mkdir(mode=0o700)
        (a.output/'wireless-calibration-dt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        raise SystemExit(0)
    if not a.dtc: p.error('--dtc is required for calibration transformation')
    size, offset = struct.unpack_from('>II', image, 32)
    if image[offset:offset+size] != raw or offset+size != len(image):
        raise ValueError('calibration DT framing differs')
    dtb = prepare(raw, contract, a.dtc)
    framed = bytearray(image[:offset]+dtb)
    struct.pack_into('>I', framed, 4, len(framed)); struct.pack_into('>I', framed, 32, len(dtb))
    a.output.mkdir(mode=0o700)
    artifacts = {'kernel-runtime-calibration.dtb': dtb,
                 'kernel-runtime-calibration.dtimg': framed}
    for name, data in artifacts.items():
        (a.output/name).write_bytes(data)
    receipt = {'version': 1, 'input-dtb-sha256': hashlib.sha256(raw).hexdigest(),
               'contract-sha256': hashlib.sha256(json.dumps(contract, sort_keys=True).encode()).hexdigest(),
               'artifacts': {n: hashlib.sha256(d).hexdigest() for n, d in artifacts.items()},
               'embedded-unit-addresses-and-radio-eeprom': False,
               'semantic-check': 'Only declared EEPROM firmware substitution and address deletion; every other DT property preserved',
               'software-integration-complete': False, 'hardware-qualified': False,
               'deployment-authorised': False}
    (a.output/'wireless-calibration-dt.json').write_text(json.dumps(receipt, indent=2)+'\n')
