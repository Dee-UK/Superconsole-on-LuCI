"""Versioned per-unit calibration requirements shared by producer and consumers."""
import re

CONFIG = {'CONFIG_FW_LOADER': 'y', 'CONFIG_FW_LOADER_USER_HELPER': 'y',
          'CONFIG_FW_LOADER_USER_HELPER_FALLBACK': 'y'}
FIELDS = {'version', 'source', 'driver', 'property', 'factory-partition',
          'radios', 'remove-mac-addresses-from', 'software-integration-complete'}


def relative(value):
    return (isinstance(value, str) and 0 < len(value) <= 255 and
            re.fullmatch(r'[A-Za-z0-9_./-]+', value) is not None and
            not value.startswith('/') and not value.endswith('/') and
            '..' not in value and '//' not in value)


def node(value):
    return (isinstance(value, str) and 1 < len(value) <= 1024 and
            re.fullmatch(r'/[A-Za-z0-9_@,./+-]+', value) is not None and
            '..' not in value and '//' not in value and not value.endswith('/'))


def validate(contract, resolved=False):
    extra = {'required-config', 'observed-config', 'configuration-requirements-met'} if resolved else set()
    if not isinstance(contract, dict) or set(contract) != FIELDS | extra:
        raise ValueError('invalid wireless calibration contract fields')
    if type(contract['version']) is not int or contract['version'] != 1:
        raise ValueError('unsupported wireless calibration contract')
    if (contract['source'] != 'linux-firmware-loader' or contract['driver'] != 'mt7915' or
            contract['property'] != 'mediatek,eeprom-firmware' or
            type(contract['software-integration-complete']) is not bool):
        raise ValueError('unsupported wireless calibration implementation')
    factory = contract['factory-partition']
    if (not isinstance(factory, dict) or set(factory) != {'name', 'filesystem', 'read-only'} or
            not isinstance(factory.get('name'), str) or
            not re.fullmatch(r'[A-Za-z0-9_-]+', factory.get('name', '')) or
            factory.get('filesystem') not in ('yaffs2', 'ubifs', 'squashfs') or
            factory.get('read-only') is not True):
        raise ValueError('factory calibration must have a native read-only filesystem source')
    rows = contract['radios']
    if not isinstance(rows, list) or not rows:
        raise ValueError('missing calibration consumers')
    nodes, names = set(), set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {'node', 'firmware', 'factory-file', 'offset', 'length'}:
            raise ValueError('invalid radio calibration record')
        if (not node(row['node']) or not relative(row['firmware']) or
                not relative(row['factory-file']) or type(row['offset']) is not int or
                not 0 <= row['offset'] <= 0xffffffff-3584 or
                type(row['length']) is not int or row['length'] != 3584):
            raise ValueError('invalid MT7915 calibration requirement')
        if row['node'] in nodes or row['firmware'] in names:
            raise ValueError('duplicate radio calibration allocation')
        nodes.add(row['node']); names.add(row['firmware'])
    scrub = contract['remove-mac-addresses-from']
    if not isinstance(scrub, list) or any(not node(p) for p in scrub) or len(set(scrub)) != len(scrub):
        raise ValueError('invalid explicit DT address scrub selection')
    if resolved:
        if (contract['required-config'] != CONFIG or
                not isinstance(contract['observed-config'], dict) or
                set(contract['observed-config']) != set(CONFIG) or
                any(v not in ('y', 'm', 'n') for v in contract['observed-config'].values()) or
                type(contract['configuration-requirements-met']) is not bool or
                contract['configuration-requirements-met'] != (contract['observed-config'] == CONFIG)):
            raise ValueError('wireless calibration config evidence differs')
    return contract


def verify_nodes(nodes, contract):
    """The declared runtime source must be the source in every actual radio DT."""
    for row in contract['radios']:
        values = nodes.get(row['node'], {})
        if (values.get(contract['property']) != row['firmware'].encode('ascii')+b'\0' or
                'mediatek,eeprom-data' in values or 'mediatek,mtd-eeprom' in values or
                b'eeprom' in values.get('nvmem-cell-names', b'').split(b'\0')):
            raise ValueError('wireless calibration DT source differs')
    for path, values in nodes.items():
        if (any(key in values for key in ('mac-address', 'local-mac-address', 'serial-number', 'mediatek,eeprom-data')) or
                len(values.get('address', b'')) == 6):
            raise ValueError('embedded unit identity remains in generic DT: '+path)
