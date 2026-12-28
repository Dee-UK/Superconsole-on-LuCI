#!/bin/bash
# MediaTek LK boot signing (board step; private inputs; no device access). Consumes the
# unsigned boot image of a firmware-assembly distribution build, a reference boot image LK
# accepts, and the board signer key.
#
#  1. Replay: re-sign the reference's own unsigned image. Its signed contents (signed image
#     with the signature value zeroed) must equal the stock image's, and both signatures
#     must verify with the key's public half.
#  2. Candidate: sign twice. Both signatures verify; the unsigned prefix is the input byte
#     for byte; the signed contents are identical; only the RSA-PSS signature bytes differ
#     (randomised salt). The first signing is the candidate. The signed image fits the selected partition.
# Private outputs.
set -euo pipefail
umask 077
A="$SCBUILD_ARTIFACTS"
P=/work/product/src
SIGN="$P/distribution/openwrt/targets/common/sign-lk-boot.py"
# Frozen inputs before the common signer still carry the original target path.
if [ ! -f "$SIGN" ]; then
  family=$(python3 -I -c 'import sys,tomllib; print(tomllib.load(open(sys.argv[1],"rb"))["boot"]["header"]["board"])' "$P/devices/${SC_BOARD:?}/image.toml")
  SIGN="$P/distribution/openwrt/targets/$family/sign-lk-boot.py"
fi
REF=/work/reference/reference-boot.img
KEY=/work/signer/security/sign_master/hsm_test_keys/RSA2048/IMAGE_prvk.pem
CONTRACT="$P/devices/${SC_BOARD:?select the target board explicitly}/image.toml"
PART=$(python3 -I -c 'import sys,tomllib; print(tomllib.load(open(sys.argv[1],"rb"))["boot"]["partition"])' "$CONTRACT")
[[ "$PART" =~ ^boot_[ab]$ ]] || exit 1
CAND=
if [ -d /work/candidate ]; then
  CAND="/work/candidate/$PART-unsigned.img"
  test -f "$CAND" || { echo "Expected $PART candidate"; exit 1; }
fi
test -f "$REF" && test -f "$KEY" && test -f "$CONTRACT"
python3 -I - "$SIGN" "$REF" "$KEY" "$CONTRACT" "$A" "$CAND" <<'PY'
import importlib.util, json, sys, tomllib
from pathlib import Path
sign_py, ref_p, key, contract, out, cand_p = sys.argv[1:]
s = importlib.util.spec_from_file_location('sg', sign_py); sg = importlib.util.module_from_spec(s); s.loader.exec_module(sg)
key, out = Path(key), Path(out)
ref = Path(ref_p).read_bytes(); r = sg.split_signed(ref)
rtbs = r['der'][r['tbs'][0]:r['tbs'][1]]
stock = sg.report(ref[:r['end']], rtbs, rtbs, r['cert1'])
signed, rep = sg.sign(ref, r['unsigned'], key)
ok = rep['signed_contents_sha256'] == stock['signed_contents_sha256'] and len(signed) == r['end']
json.dump({'stock': stock, 'replay': rep, 'replay_contents_identical': ok}, open(out / 'replay.json', 'w'), indent=1)
if not ok:
    sys.exit('reference replay differs from the stock signed contents')
if not cand_p:
    sys.exit(0)
boot = tomllib.loads(Path(contract).read_text())['boot']
part, label = boot['partition_bytes'], boot['partition']
unsigned = Path(cand_p).read_bytes()
a, ra = sg.sign(ref, unsigned, key)
b, rb = sg.sign(ref, unsigned, key)
o, n = ra['signature_offset'], ra['signature_bytes']
checks = {
    'unsigned_prefix_identical': sg.split_signed(a)['unsigned'] == unsigned,
    'signed_contents_identical': ra['signed_contents_sha256'] == rb['signed_contents_sha256'],
    'only_signature_differs': (o, n) == (rb['signature_offset'], rb['signature_bytes'])
        and a[:o] == b[:o] and a[o + n:] == b[o + n:],
    'signatures_randomised': ra['signature_sha256'] != rb['signature_sha256'],
    'cert1_is_stock': ra['cert1_sha256'] == stock['cert1_sha256'],
    f'fits_{label}': len(a) <= part,
}
(out / f'{label}-signed.img').write_bytes(a)
json.dump(ra, open(out / 'sign.json', 'w'), indent=1)
json.dump({'schema': 1, 'checks': checks, f'{label}_bytes': part,
           'deterministic': {'unsigned_sha256': ra['unsigned_sha256'], 'tbs_sha256': ra['candidate_tbs_sha256'],
                             'cert1_sha256': ra['cert1_sha256'], 'signed_contents_sha256': ra['signed_contents_sha256'],
                             'signed_bytes': ra['signed_bytes'], 'signature_offset': o, 'signature_bytes': n},
           'randomised': {'scheme': ra['signature_scheme'],
                          'candidate_signature_sha256': ra['signature_sha256'],
                          'second_signing_signature_sha256': rb['signature_sha256'],
                          'candidate_signed_sha256': ra['signed_sha256']},
           'note': 'Compare signed candidates by signed_contents_sha256; signed_sha256 names one signing.'},
          open(out / 'signing-reproducibility.json', 'w'), indent=1)
bad = [k for k, v in checks.items() if not v]
sys.exit('signing checks failed: ' + ', '.join(bad) if bad else 0)
PY
if [ -z "$CAND" ]; then
  printf '%s\n' 'Signer replay only: reference re-signed with identical signed contents; no candidate' > "$A/BUILD-STATUS.txt"
  exit 0
fi
cp "$CAND" "$A/"
( cd "$A" && sha256sum "$PART-signed.img" "$PART-unsigned.img" > SHA256SUMS.boot )
printf '%s\n' "Signed $PART for the board: reference replay identical; candidate signature verifies with the image key" \
  'Deterministic identity: signed_contents_sha256 (signature value zeroed); signature bytes are randomised RSA-PSS' \
  'PRIVATE. Not hardware-qualified. Use only within existing hardware authority (AGENTS.md). Signing grants no deployment or release rights.' > "$A/BUILD-STATUS.txt"
