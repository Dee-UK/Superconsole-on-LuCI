#!/bin/bash
# Native application feed composition, shared by SDK APK and firmware builds.
# P is the pinned product source root. Optional argument 3 selects source payloads;
# omitted means the complete image feed. Metadata stays available to native OpenWrt.
# Unselected providers, private inputs and theme data are never read.
sc_feed_selected() {
  [ "$sc_feed_selection" = '*' ] && return 0
  case " $sc_feed_selection " in *" $1 "*) return 0 ;; *) return 1 ;; esac
}

compose_product_feed() {
local sc_feed_selection=${3-*}
# OpenWrt passes one package per line, the SDK passes a space-separated list.
sc_feed_selection=${sc_feed_selection//[[:space:]]/ }
FEED=$1
rm -rf "$FEED" && cp -R "$P/product/superconsole/packages/feed" "$FEED"
if sc_feed_selected superconsole-core; then
  mkdir -p "$FEED/superconsole-core/src"
  cp -R "$P/product/superconsole/core/lib" "$P/product/superconsole/core/rpc" "$P/product/superconsole/core/acl" "$FEED/superconsole-core/src/"
fi
if sc_feed_selected superconsole-radiod || sc_feed_selected superconsole-mipc-scan; then
  mkdir -p "$FEED/superconsole-radiod/src"
  cp -R "$P/product/superconsole/radio/engine/." "$FEED/superconsole-radiod/src/"
fi
if sc_feed_selected luci-app-superconsole-system; then
# System UI: the accepted E5 composition's LuCI enhancements, checked against
# their PROVENANCE.json (files changed on purpose are listed under 'changes').
cp -R "$P/product/superconsole/system-ui/root" "$P/product/superconsole/system-ui/src" "$FEED/luci-app-superconsole-system/"
python3 -I - "$P/product/superconsole/system-ui" <<'PY'
import hashlib, json, sys
from pathlib import Path
b = Path(sys.argv[1]); prov = json.loads((b / 'PROVENANCE.json').read_text())
changed = {c['file'] for c in prov.get('changes', [])}
bad = [k for k, v in prov['files'].items() if k not in changed and hashlib.sha256((b / 'root' / k).read_bytes()).hexdigest() != v['sha256']]
bad += [k for k, v in prov.get('sources', {}).items() if hashlib.sha256((b / k).read_bytes()).hexdigest() != v['sha256']]
sys.exit('system UI differs from PROVENANCE.json: %s' % bad if bad else 0)
PY
fi
case " $sc_feed_selection " in
' * '|*" superconsole-t750-backend-"*)
# T750 radio backend: shared SDK helpers (product/superconsole/backends/t750),
# checked against its PROVENANCE.json before packaging.
cp -R "$P/product/superconsole/backends/t750/lua" "$P/product/superconsole/backends/t750/src" "$P/product/superconsole/backends/t750/libexec" "$P/product/superconsole/backends/t750/rpcd" "$P/product/superconsole/backends/t750/config" "$FEED/superconsole-t750-backend/"
python3 -I - "$P/product/superconsole/backends/t750" <<'PY'
import hashlib, json, sys
from pathlib import Path
b = Path(sys.argv[1]); prov = json.loads((b / 'PROVENANCE.json').read_text())
bad = [k for k, v in prov['files'].items() if hashlib.sha256((b / k).read_bytes()).hexdigest() != v['sha256']]
sys.exit('T750 backend differs from PROVENANCE.json: %s' % bad if bad else 0)
PY
;;
esac
if sc_feed_selected luci-app-superconsole; then
# LuCI packages: luci.mk installs htdocs/ and root/ from the package directory. Without
# these the selected UI and theme would be empty packages (E5 candidate 3, 29 Nov).
cp -R "$P/product/superconsole/ui/htdocs" "$P/product/superconsole/ui/root" "$FEED/luci-app-superconsole/"
fi
if sc_feed_selected luci-theme-superconsole; then
# Theme: the accepted upstream Footstrap package (CAS luci-theme-footstrap-0.14.2-ipk) plus the
# SuperConsole overlay from Git; every resulting file is checked against PROVENANCE.json.
TH="$FEED/luci-theme-superconsole" THU=/work/theme-upstream/footstrap-0.14.2.ipk THX=/work/theme-unpack
echo "c96a5dd23111c171a855158cac963a03fcccbe26a77b794a34241f6415936065  $THU" | sha256sum -c - >/dev/null \
  || { echo "ERROR: upstream theme package (CAS luci-theme-footstrap-0.14.2-ipk) missing or changed"; return 1; }
rm -rf "$THX" && mkdir -p "$THX/d" "$TH/htdocs" "$TH/root" && tar -xzf "$THU" -C "$THX" ./data.tar.gz && tar -xzf "$THX/data.tar.gz" -C "$THX/d"
cp -R "$THX/d/www/." "$TH/htdocs/"
for d in etc usr lib; do cp -R "$THX/d/$d" "$TH/root/"; done
rm -rf "$TH/root/usr/lib/lua"
cp -R "$P/product/superconsole/theme/overlay/htdocs/." "$TH/htdocs/"
cp -R "$P/product/superconsole/theme/overlay/root/." "$TH/root/"
python3 -I - "$P/product/superconsole/theme/PROVENANCE.json" "$TH" <<'PY' || return 1
import hashlib, json, sys
from pathlib import Path
want, root = json.load(open(sys.argv[1]))["files"], Path(sys.argv[2])
got = {str(f.relative_to(root)): hashlib.sha256(f.read_bytes()).hexdigest()
       for d in ("htdocs", "root") for f in sorted((root / d).rglob("*")) if f.is_file()}
if got != want:
    sys.exit("theme files differ from PROVENANCE.json: %s" % sorted(set(got.items()) ^ set(want.items()))[:4])
print("theme verified: %d files" % len(got))
PY

# The theme is Footstrap-derived (Apache-2.0, like LuCI): ship the licence and provenance.
[ -f "$2" ] || { echo "ERROR: $2 missing (Apache-2.0 text for luci-theme-superconsole)"; return 1; }
mkdir -p "$FEED/luci-theme-superconsole/root/usr/share/doc/luci-theme-superconsole"
cp "$2" "$P/product/superconsole/theme/PROVENANCE.json" "$FEED/luci-theme-superconsole/root/usr/share/doc/luci-theme-superconsole/"
fi
}

