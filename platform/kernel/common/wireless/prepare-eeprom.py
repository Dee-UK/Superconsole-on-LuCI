#!/usr/bin/env python3
"""Apply one opt-in mt76 calibration contract to exact MT6890/MT6990 sources."""
import argparse
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
CORE = 'drivers/net/wireless/mediatek/mt76/eeprom.c'
RADIO = 'drivers/net/wireless/mediatek/mt76/mt7915/eeprom.c'
BINDING = 'Documentation/devicetree/bindings/net/wireless/mediatek,mt76.yaml'
PROPERTY = 'mediatek,eeprom-firmware'
sha = lambda data: hashlib.sha256(data).hexdigest()


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('wireless source context differs')
    return text.replace(old, new, 1)


def transform(name, raw):
    text = raw.decode()
    if name == CORE:
        text = once(text, '#include <linux/of.h>', '#include <linux/firmware.h>\n#include <linux/of.h>')
        text = once(text, 'static int mt76_get_of_eeprom_data(',
                    (BASE/'mt76-eeprom-firmware.inc').read_text()+'\nstatic int mt76_get_of_eeprom_data(')
        text = once(text, '\treturn !mt76_get_of_eeprom(dev, dev->eeprom.data, len);',
                    '\tif (of_property_present(dev->dev->of_node, "'+PROPERTY+'")) {\n'
                    '\t\tint ret = mt76_get_eeprom_firmware(dev, dev->eeprom.data, len);\n\n'
                    '\t\treturn ret ? ret : 1;\n\t}\n\n'
                    '\treturn !mt76_get_of_eeprom(dev, dev->eeprom.data, len);')
        marker = '\tif (!is_valid_ether_addr(phy->macaddr)) {'
        text = once(text, marker,
                    '\tif (of_property_present(np, "'+PROPERTY+'")) {\n'
                    '\t\tif (err && (of_property_present(np, "mac-address") ||\n'
                    '\t\t\t    of_property_present(np, "local-mac-address") ||\n'
                    '\t\t\t    of_property_present(np, "address") ||\n'
                    '\t\t\t    of_property_match_string(np, "nvmem-cell-names", "mac-address") >= 0))\n'
                    '\t\t\treturn err;\n'
                    '\t\treturn is_valid_ether_addr(phy->macaddr) ? 0 : -EINVAL;\n'
                    '\t}\n\n'+marker)
    elif name == RADIO:
        text = once(text, '#include <linux/firmware.h>', '#include <linux/firmware.h>\n#include <linux/of.h>')
        text = once(text, 'if (!fw || !fw->data) {',
                    'if (!fw || !fw->data || fw->size < mt7915_eeprom_size(dev)) {')
        text = once(text, 'if (ret != -EINVAL)',
                    'if (ret != -EINVAL ||\n'
                    '\t\t    of_property_present(dev->mt76.dev->of_node, "'+PROPERTY+'"))')
        text = once(text, '\tmt7915_eeprom_load_precal(dev);',
                    '\tret = mt7915_eeprom_load_precal(dev);\n'
                    '\tif (ret && of_property_present(dev->mt76.dev->of_node, "'+PROPERTY+'"))\n'
                    '\t\treturn ret;')
    elif name == BINDING:
        marker = '  mediatek,eeprom-data:\n'
        text = once(text, marker, '  '+PROPERTY+':\n'
                    '    $ref: /schemas/types.yaml#/definitions/string\n'
                    '    description: |\n'
                    '      Relative Linux firmware-loader name for exact per-unit EEPROM data.\n'
                    '      Mutually exclusive with embedded EEPROM, MTD EEPROM and an EEPROM\n'
                    '      NVMEM cell. Missing, invalid or short data fails probe; no default\n'
                    '      calibration or random address substitutes for this explicit source.\n\n'+marker)
    else:
        raise ValueError('unknown wireless source path')
    return text.encode()


def prepare(tree, soc):
    lock = json.loads((BASE/'source.lock.json').read_text())
    rows = lock['sources'][soc]
    outputs = {}
    # Validate every input and output before writing any file.
    for name, row in rows.items():
        path = tree/name
        if any(p.is_symlink() for p in (path, *path.parents)):
            raise ValueError('wireless source symlink')
        raw = path.read_bytes()
        if sha(raw) != row['before']:
            raise ValueError('wireless preimage differs: '+name)
        result = transform(name, raw)
        if sha(result) != row['after']:
            raise ValueError('wireless output differs: '+name)
        outputs[name] = result
    for name, data in outputs.items():
        (tree/name).write_bytes(data)
    return {'version': 1, 'soc': soc, 'property': PROPERTY, 'files': rows,
            'legacy-source-selection-unchanged': True,
            'default-eeprom-minimum-size-checked': True,
            'hardware-qualified': False, 'deployment-authorised': False}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--tree', type=Path, required=True)
    p.add_argument('--soc', choices=('mt6890', 'mt6990'), required=True)
    p.add_argument('--receipt', type=Path, required=True)
    a = p.parse_args()
    if a.receipt.exists():
        raise ValueError('wireless receipt already exists')
    a.receipt.write_text(json.dumps(prepare(a.tree, a.soc), indent=2)+'\n')
