# E5 native PPE both-unicast corrective cohort — 1 December 2026

Frozen `e5-6.12.112-sc-combined.5`, integration lock
`devices/e5-250ma/combined-5-kernel.lock.json`. Prior frozen cohorts are unchanged.

Observed candidate5.3/combined.4 trial evidence proves hardware return traffic and
safe same-connection software fallback on both direct and DSA sockets. Upload
hardware counters remain zero; bidirectional acceleration is not accepted.
The common adapter previously selected only the GDMA own-address unicast field.
It now selects both own-address and other-unicast classes, preserving broadcast,
multicast, unrelated fields, foreign-owner refusal and exact software restoration.
The MediaTek-authored upstream register-class evidence and actual-header negative
controls are recorded in the common native Ethernet implementation README/tests.

Observed software results:

- Native MT6890 gate3d3a and MT6990 gate8c61 pass. The actual-source sanitizer0cac
  exercises the same implementation; tools36 corrects its owned-source hash pin.
- Original9647 and independent reproduction9908, both sourcef73da8a/tools36,
  reproduce all76 compiler artifacts. Independent ELF/bootstrap/source/firmware
  derivations match. All58 modules/3247 CRC imports are retained;442 inherited
  warning signatures pass the existing baseline, with none new or increased.
- Config, DT, bootstrap, modules and other native feature receipts are unchanged
  from combined.4. Four compiler artifacts differ: Image.gz, System.map,
  boot-success-symbols.txt and eth-host-source.json. The protected boot-success
  source/contract is unchanged; its symbol listing reflects the new linked image.
- Existing producer and OpenWrt consumer admission pass. All90 canonical release
  artifacts and the complete22,241,280-byte tar reproduce. Both76-artifact native
  archives and the canonical CAS archive were independently read back from NAS.

Canonical CAS SHA256:
`5fdb073def125e36b7b702aeda3439f3fee91cc52e8a2d9173bcc10b0bb36faf`.
Image.gz SHA256:
`00ab9e9d62edee4885fc71bc665d3347fc12f91e5ae0dd1067f984b083533e25`.
Runtime notes SHA256:
`169b90e04d99375402a46821207360938f9406a9a60ec5d9515cbea328daf706`.

This is software firmware-assembly admission, not hardware qualification or
deployment authority. Candidate5.3 remains installed, with offload disabled and
boot-success disarmed. Subsequent firmware assembly must use the existing
pipeline/cache/APKs and native OpenWrt controls. A new owner-approved trial must
establish bidirectional hardware counters, payload integrity and same-connection
fallback, using the existing quiet-polling procedure. No protocol expansion or WED.

The independent common OpenWrt metadata-staging fix retains the already qualified
`modules.builtin.modinfo` instead of omitting it. Thirteen consumer checks and a
native stage of this real58-module cohort pass;134,329 metadata bytes are identical.
The first host staging attempt failed on BSD tar's unsupported GNU option; native
GNU staging passed without changing the existing staging contract.

Full local derivation/publication inputs are in
`scratch/e5-ppe-unicast-20261201/`. The retained original9647 workspace remains an
engineering pin pending independent preservation of its full debug/source outputs.
Failed stale-pin gates538c/3711 remain protected; no automatic failed-workspace
reclamation or raw hardware-evidence upload is authorised by this publication.
