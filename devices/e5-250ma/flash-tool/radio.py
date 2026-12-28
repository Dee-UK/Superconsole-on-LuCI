"""Compose only the existing SuperConsole radio tab and its two RPC providers."""
from pathlib import Path
import json
import sys

src = Path(sys.argv[1])
recipe = src / 'scripts/build-release.py'
text = recipe.read_text()
# Select files in the build directory before the recipe hashes and packages them.
start = text.index("for p in payload.rglob('*'):")
end = text.index("def archive(entries):")
tail = text[start:end].replace("Native LuCI Y5 radio", "Native LuCI E5 radio")
tail = tail.replace("['/etc/config/superconsole_cellular']", "[]")
tail = tail.replace("(control/'conffiles').write_text('/etc/config/superconsole_cellular\\n');", "")
assert "control/'conffiles'" not in tail and "Native LuCI E5" in tail
selection = """
acl=payload/'usr/share/rpcd/acl.d/luci-app-superconsole.json'
groups=json.loads(acl.read_text())
groups={k:groups[k] for k in ['luci-app-superconsole-read','luci-app-superconsole-radio-control']}
del groups['luci-app-superconsole-read']['read']['ubus']['superconsole.cellular']
acl.write_text(json.dumps(groups,indent=2)+'\\n')
keep={acl}
for folder, names in {
    'usr/share/luci/menu.d': 'luci-app-superconsole.json luci-app-superconsole-trial.json',
    'usr/libexec/rpcd': 'superconsole.openwrt superconsole.radio',
    'usr/libexec/superconsole': 'radio-snapshot radio-config radio-engine radio-job package-postinst',
    'usr/lib/e5-radio/e5-modem-compat/lib': 'libqlril.so libqlnet.so',
    'usr/lib/lua/superconsole': 'radio.lua radio_flock.so radio_control.lua radio_detail.lua radio_lock.lua radio_runtime.lua radio_status.lua network.lua system.lua system_metrics.lua handoff_observer.lua handoff_observer_store.lua',
    'www/luci-static/resources/view/superconsole': 'status.js carriers.js locks.js scan.js whitelist.js',
    'www/luci-static/resources/superconsole': 'model.js native-radio.js controls.js native-controls.js radio-native.css',
}.items():
    keep.update(payload/folder/n for n in names.split())
keep.update((payload/'www/luci-static/resources/superconsole/operators').glob('*.svg'))
assert all(p.is_file() for p in keep)
for p in payload.rglob('*'):
    if p.is_file() and p not in keep:
        p.unlink()
"""
recipe.write_text(text[:start] + selection + tail + text[end:])
