#!/usr/bin/env python3
"""Exercise the native operator client's refusal boundary, without a device."""
import argparse
import subprocess

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('binary')
a = p.parse_args()
node = '/dev/gpio-stepper-nonexistent-fixture'
cases = [[], [node], [node, 'wrong'], [node, 'move'], [node, 'move', '1'],
         [node, 'info', 'extra']]
for value in ('0', '9', '-9', '2147483648', '-2147483649', '1x', '', '9999999999999999999999'):
    cases.append([node, 'move', value, '10000'])
for value in ('0', '3999', '10001', '-1', '1x'):
    cases.append([node, 'move', '1', value])
for value in ('0', '-1', '101', 'invalid'):
    cases.append([node, 'move', '8', '10000', value])
for args in cases:
    result = subprocess.run([a.binary, *args], capture_output=True, timeout=3)
    assert result.returncode == 2 and b'usage:' in result.stderr, args
for args in ([node, 'info'], [node, 'move', '1', '10000'],
             [node, 'move', '-1', '4000'], [node, 'move', '8', '10000', '20']):
    result = subprocess.run([a.binary, *args], capture_output=True, timeout=3)
    assert result.returncode in (1, 2) and not result.stdout, args
print(f'PASS {len(cases)} argument refusals and4 valid-shape no-device refusals; no ioctl/motion qualification')
