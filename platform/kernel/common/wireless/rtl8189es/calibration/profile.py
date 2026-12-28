#!/usr/bin/env python3
"""Encode the preserved RTL8188E/RTL8189ES calibration profile for software tests.

This is a RAM shadow input, never an OTP/efuse programming image. The first
seven stock lines are hexadecimal arrays; thermal/crystal scalars are decimal
set_mib integers. Region remains native OpenWrt configuration, not calibration.
"""
import re

FIELDS = ['pwrlevelCCK_A', 'pwrlevelCCK_B', 'pwrlevelHT40_1S_A',
          'pwrlevelHT40_1S_B', 'pwrdiffHT40_2S', 'pwrdiffHT20', 'pwrdiffOFDM',
          'ther', 'xcap']


def encode(cal, mac, rf):
    lines = cal.decode('ascii').splitlines()
    if len(lines) != 9 or any(not re.fullmatch('[0-9a-fA-F]{28}', x) for x in lines[:7]):
        raise ValueError('expected seven fourteen-byte arrays and two decimal scalars')
    if any(not re.fullmatch('[0-9]{1,2}', x) for x in lines[7:]):
        raise ValueError('thermal/crystal values must be decimal, as in stock set_mib')
    live = {}
    for line in rf.decode('ascii').splitlines():
        if ':' not in line:
            continue
        key, value = (part.strip() for part in line.split(':', 1))
        if key not in FIELDS:
            continue
        if key in live:
            raise ValueError('ambiguous duplicate stock RF field')
        live[key] = value
    if any(live.get(n) != v for n, v in zip(FIELDS, lines)):
        raise ValueError('factory record differs from stock live RF settings')
    if not re.fullmatch('(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}', mac):
        raise ValueError('invalid MAC')
    addr = bytes.fromhex(mac.replace(':', ''))
    if addr[0] & 1 or addr == bytes(6):
        raise ValueError('unicast nonzero factory MAC required')
    arrays = [bytes.fromhex(x) for x in lines[:7]]
    if any(x > 63 for a in arrays[:4] for x in a):
        raise ValueError('power index outside RTL8188E range')
    # The physical chip is one-path/one-stream. Do not silently reinterpret
    # unsupported two-stream corrections or channel-varying packed differences.
    if any(arrays[4]) or any(len(set(a)) != 1 or a[0] >> 4 != a[0] & 15 for a in arrays[5:]):
        raise ValueError('factory differences require an unsupported mapping')
    thermal, crystal = map(int, lines[7:])
    if thermal > 63 or crystal > 63:
        raise ValueError('thermal/crystal value outside six-bit range')
    return (b'ER701CAL' + bytes([1]) + bytes(7) + addr + bytes([thermal, crystal])
            + b''.join(arrays) + bytes(6))



def encode_verified(cal, backup, mac, rf):
    if cal != backup:
        raise ValueError("redundant factory records disagree")
    return encode(cal, mac, rf)
