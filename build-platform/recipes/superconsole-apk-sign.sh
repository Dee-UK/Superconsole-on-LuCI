#!/bin/bash
# Publish existing native APK payloads with one persistent development identity.
# No compilation, private-key output, custom signing service or device operation.
set -euo pipefail
umask 077
A="$SCBUILD_ARTIFACTS"
SDK=$(find /work/sdk -mindepth 1 -maxdepth 1 -type d -name 'openwrt-sdk-*')
APK="$SDK/staging_dir/host/bin/apk"
KEY=/work/signing/private.pem
PUB=/work/public/superconsole-development.pem
SC_APK_TAMPER_FILE=''
trap 'rm -f "$KEY" "${SC_APK_TAMPER_FILE:-}"' EXIT
test "$(stat -c %a "$KEY")" = 600
test "$(stat -c %a /work/signing)" = 700
mkdir -p "$A/apks" "$A/keys" "$A/metadata" /work/empty-keys /work/index-check
openssl pkey -in "$KEY" -pubout -out /tmp/derived-public.pem 2>/dev/null
cmp "$PUB" /tmp/derived-public.pem
cp "$PUB" "$A/keys/superconsole-development.pem"
chmod 644 "$A/keys/superconsole-development.pem"
mkdir -p /work/index-check/etc/apk/keys /work/index-check/empty-keys
cp "$PUB" /work/index-check/etc/apk/keys/superconsole-development.pem
# The SDK executable requires a native APK database for verification/listing.
# Initialise an empty isolated database; no package, script or network operation.
"$APK" --root /work/index-check --no-network \
  --repositories-file /dev/null add --initdb --usermode --no-scripts > "$A/database-init.log" 2>&1
apk() { "$APK" --root /work/index-check "$@"; }
count=0
preserved=0
signed=0
for input in /work/packages/*.apk; do
  test -f "$input"
  name=$(basename "$input")
  output="$A/apks/$name"
  apk adbdump "$input" > /tmp/before.dump
  cp "$input" "$output"
  chmod u+w "$output"
  # Preserve existing programme publications byte-for-byte. Only new SDK/CAS
  # inputs need standard native signing; rebuilding an index must not silently
  # replace an accepted package's signature/hash at the same version.
  if apk --keys-dir etc/apk/keys --no-network verify "$input" >> "$A/input-trust.log" 2>&1; then
    cmp "$input" "$output"
    preserved=$((preserved + 1))
  else
    # Only adbsign replaces the pinned input's unavailable ephemeral signature.
    # Subsequent package/index verification and all live operations stay strict.
    apk adbsign --allow-untrusted --reset-signatures --sign-key "$KEY" "$output"
    signed=$((signed + 1))
  fi
  apk --keys-dir etc/apk/keys --no-network verify "$output" >> "$A/signature-verification.log" 2>&1
  apk adbdump "$output" > "$A/metadata/${name%.apk}.adbdump.txt"
  python3 -I - /tmp/before.dump "$A/metadata/${name%.apk}.adbdump.txt" <<'PY'
import sys
from pathlib import Path
def contents(p):
    lines=Path(p).read_text().splitlines()
    if 'info:' not in lines or not any(s.startswith('paths:') for s in lines):
        raise ValueError('native APK metadata/payload hashes absent')
    return [s for s in lines if not s.startswith('#')]
if contents(sys.argv[1])!=contents(sys.argv[2]):
    raise ValueError('package metadata, scripts or payload hashes changed during signing')
PY
  if apk --keys-dir empty-keys --no-network verify "$output" >> "$A/empty-trust-rejection.log" 2>&1; then
    echo 'ERROR: package accepted without its trust key' >&2; exit 1
  fi
  count=$((count + 1))
done
test "$count" -gt 0
# Native repository loading verifies the index without resolving runtime dependencies.
apk --keys-dir etc/apk/keys mkndx --sign-key "$KEY" -o "$A/apks/packages.adb" "$A/apks/"*.apk > "$A/index-generation.log" 2>&1
apk --keys-dir etc/apk/keys --no-network --no-cache \
  --repositories-file /dev/null --repository "$A/apks/packages.adb" \
  search --all '*' > "$A/index-verification.log" 2>&1
# Verify the actual publication set, without a candidate/package-name allowlist.
python3 -I - "$A" <<'PYVERIFY'
from pathlib import Path
import re, sys
root = Path(sys.argv[1])
expected = set()
for p in (root / 'metadata').glob('*.adbdump.txt'):
    info = p.read_text().split('paths:', 1)[0]
    name = re.search(r'^  name: (.+)$', info, re.M)
    version = re.search(r'^  version: (.+)$', info, re.M)
    if not name or not version:
        raise ValueError('native package identity missing')
    expected.add(name[1] + '-' + version[1])
loaded = set((root / 'index-verification.log').read_text().splitlines())
if not expected or loaded != expected:
    raise ValueError('native signed index does not contain exactly the published packages')
PYVERIFY
SC_APK_TAMPER_FILE=$(mktemp /tmp/sc-apk-tamper.XXXXXX)
cp "$A/apks/$(basename "$(find /work/packages -name '*.apk' | head -1)")" "$SC_APK_TAMPER_FILE"
chmod u+w "$SC_APK_TAMPER_FILE"
# A flipped final compressed byte can affect only framing/padding. Decode the
# pinned SDK's raw-deflate ADB container without changing content/signatures;
# native verify must accept this control before authenticated metadata is changed.
python3 -I - "$SC_APK_TAMPER_FILE" <<'PYCONTROL'
from pathlib import Path
import sys, zlib
p=Path(sys.argv[1]);b=p.read_bytes()
if b[:4]==b'ADBd': b=zlib.decompress(b[4:],-15)
if b[:4]!=b'ADB.': raise ValueError('unsupported native APK control encoding')
p.write_bytes(b)
PYCONTROL
apk --keys-dir etc/apk/keys --no-network verify "$SC_APK_TAMPER_FILE" > "$A/tamper-control.log" 2>&1
python3 -I - "$SC_APK_TAMPER_FILE" > "$A/tamper-mutation.log" <<'PYTAMPER'
from pathlib import Path
import struct, sys
p=Path(sys.argv[1]);b=bytearray(p.read_bytes())
if len(b)<12 or b[:4]!=b'ADB.': raise ValueError('native uncompressed ADB control required')
word=struct.unpack_from('<I',b,8)[0];kind=word>>30;size=word&0x3fffffff;header=4
if kind==3:
    if len(b)<24: raise ValueError('truncated extended ADB block')
    kind=word&0x3fffffff;size=struct.unpack_from('<Q',b,16)[0];header=16
if kind!=0 or size<=header or 8+((size+7)&~7)>len(b):
    raise ValueError('first authenticated ADB block absent or truncated')
offset=8+size-1
b[offset]^=1;p.write_bytes(b)
print('Mutated signed ADB metadata at offset',offset,'excluding block/compressor padding')
PYTAMPER
if apk --keys-dir etc/apk/keys --no-network verify "$SC_APK_TAMPER_FILE" >> "$A/tamper-rejection.log" 2>&1; then
  echo 'ERROR: corrupted package accepted' >&2; exit 1
fi
openssl pkey -pubin -in "$PUB" -outform DER -out /tmp/public.der 2>/dev/null
python3 -I - "$A" "$count" "$preserved" "$signed" <<'PY'
from pathlib import Path
import hashlib,json,sys
a=Path(sys.argv[1]);pub=a/'keys/superconsole-development.pem'
receipt={'schema':1,'identity':'superconsole-development-v1','purpose':'development only; separate production release identity required',
 'public-spki-sha256':hashlib.sha256(Path('/tmp/public.der').read_bytes()).hexdigest(),
 'public-pem-sha256':hashlib.sha256(pub.read_bytes()).hexdigest(),'packages':int(sys.argv[2]),
 'already-trusted-inputs-preserved':int(sys.argv[3]),'newly-signed-packages':int(sys.argv[4]),
 'package-payloads-and-metadata-unchanged':True,'signatures-verified':True,'signed-index-loaded':True,
 'empty-trust-rejected':True,'tampered-package-rejected':True,'device-accessed':False,
 'artifacts':{str(p.relative_to(a)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(a.rglob('*')) if p.is_file()}}
(a/'signing.json').write_text(json.dumps(receipt,indent=2)+'\n')
PY
if grep -R -q -E 'BEGIN (RSA |EC |ENCRYPTED )?PRIVATE KEY' "$A"; then
  echo 'ERROR: private signing material in output; publication refused' >&2; exit 1
fi
printf '%s\n' 'Native APK signatures and repository index verify; unchanged payloads, wrong trust and corruption refused. Private key is not an artifact.' > "$A/BUILD-STATUS.txt"
