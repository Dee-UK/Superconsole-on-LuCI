# Common OpenWrt source baseline

`source-lock.json` and `feeds-lock.json` reconcile the existing verified v25.12.6
fetch and SDK inputs; they introduce no new release or build environment. The
shared tree archive contains all five pinned feeds, including `video`. Their
individual Git commits and the combined archive's SHA-256 are recorded. Separate
feed tarballs have not been manufactured or claimed.

Run `python3 -I distribution/openwrt/tools/check-locks.py` before composition.
`--tree PATH` additionally compares the complete upstream feed declaration.
This checks consistency, not archive bytes or signatures: scbuild verifies CAS
content on staging; the cited fetch receipt records tag-signature verification.
The six negative/positive checks run with
`python3 -I distribution/openwrt/tests/test_locks.py`.

The current SDK is armsr/armv8. It does not provide an E5 kernel or establish
external-module ABI compatibility. Common package config, the MT6890 target,
APK closure, board image contract and reproducible product assembly remain open.
Do not substitute SDK kernel modules for the separately verified E5 cohort.
