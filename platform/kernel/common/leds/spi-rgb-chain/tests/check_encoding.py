#!/usr/bin/env python3
"""Run the actual shared encoder against independent bit-stream oracles."""
import os
from pathlib import Path
import subprocess
import tempfile

header = Path(__file__).resolve().parents[1] / 'encoding.h'
source = r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "encoding.h"
int main(void) {
  unsigned int width, value, bit, j, cases = 0;
  for (width = 3; width <= 4; width++) for (value = 0; value < 256; value++) {
    unsigned char guarded[6], oracle[4] = {0};
    memset(guarded, 0x5a, sizeof(guarded));
    for (bit = 0; bit < 8; bit++) {
      unsigned int symbol = value & (1U << (7 - bit)) ? (width == 3 ? 6 : 12) : (width == 3 ? 4 : 8);
      for (j = 0; j < width; j++) {
        unsigned int position = bit * width + j;
        if (symbol & (1U << (width - 1 - j))) oracle[position / 8] |= 1U << (7 - position % 8);
      }
    }
    assert(spi_rgb_encode(guarded + 1, value, width) == width);
    assert(!memcmp(guarded + 1, oracle, width));
    assert(guarded[0] == 0x5a && guarded[1 + width] == 0x5a);
    cases++;
  }
  for (width = 0; width < 16; width++) if (width != 3 && width != 4) {
    unsigned char data[4] = {1, 2, 3, 4}, before[4];
    memcpy(before, data, sizeof(data));
    assert(spi_rgb_encode(data, 255, width) == 0);
    assert(!memcmp(data, before, sizeof(data)));
    cases++;
  }
  printf("PASS %u actual-C RGB encoder cases; three-bit reuse, stock four-bit symbols, MSB order and bounds\n", cases);
}
'''
with tempfile.TemporaryDirectory(prefix='rgb-encoding-') as td:
    root = Path(td)
    (root / 'linux').mkdir()
    (root / 'linux/types.h').write_text('typedef unsigned char u8;\n')
    (root / 'check.c').write_text(source)
    command = [os.environ.get('CC', 'cc'), '-std=c11', '-Wall', '-Wextra', '-Werror',
               '-fsanitize=address,undefined', '-fno-omit-frame-pointer',
               '-I', str(root), '-I', str(header.parent), str(root / 'check.c'), '-o', str(root / 'check')]
    subprocess.run(command, check=True)
    subprocess.run([str(root / 'check')], check=True)
