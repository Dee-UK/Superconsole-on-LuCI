#!/usr/bin/env python3
import importlib.util, sys
from pathlib import Path
H = Path(__file__).resolve().parent
s = importlib.util.spec_from_file_location('kd', H.parent / 'tools' / 'check-kconfig-diagnostics.py')
kd = importlib.util.module_from_spec(s); s.loader.exec_module(kd)
CYCLE = """tmp/.config-package.in:1:error: recursive dependency detected!
tmp/.config-package.in:1:\tsymbol PACKAGE_luci-app-weechat depends on PACKAGE_weechat-full
tmp/.config-package.in:2:\tsymbol PACKAGE_weechat-full depends on PACKAGE_weechat-minimal
tmp/.config-package.in:3:\tsymbol PACKAGE_weechat-minimal is selected by PACKAGE_luci-app-weechat
For a resolution refer to Documentation/kbuild/kconfig-language.rst
subsection "Kconfig recursive dependency limitations"
"""
OTHER = CYCLE.replace('weechat-minimal', 'busybox')
n = 0
def t(name, r, ok):
    global n; n += 1
    if (not r['findings']) != ok:
        sys.exit(f'FAIL {name}: {r}')
t('known cycle, unselected', kd.check(CYCLE + 'WARNING: x\n', 'CONFIG_PACKAGE_busybox=y\n'), True)
t('known cycle, selected', kd.check(CYCLE, 'CONFIG_PACKAGE_weechat-full=m\n'), False)
t('unknown cycle', kd.check(OTHER, ''), False)
t('plain error', kd.check('scripts/x: error: bad\n', ''), False)
t('clean', kd.check('#\n# configuration written to .config\n', ''), True)
print(f'{n} Kconfig diagnostic checks passed')
