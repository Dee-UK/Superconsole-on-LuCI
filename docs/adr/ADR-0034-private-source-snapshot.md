# ADR-0034 — Private source snapshot

Status: Accepted for private review

Owner: dee_uk

## Decision

Begin a separate Git history with the integrated SuperConsole source, the three installer adapters and the offline modem directory. The original repository remains private. Keep generated packages and private build inputs outside this repository.

The four installer source locations now live under `devices/`. The composer checks file digests locally. The Y5 ext4 resize uses the original release timestamp. Historical source IDs describe provenance in the private archive.

Replace private storage paths with portable labels. The build checkpoint in IMP-0001 records its original digest and the reviewed copy. Technical records retain historical build IDs. Session transcripts and handovers stay in the archive. No controller authority is transferred.

## Evidence

All five locally built 0.5.2 executables match the private reference executables byte for byte. No hardware was written for the migration.

The directory scanner matched a reserved example SIP address, an LTE standard table number and the maximum unsigned 48-bit millisecond counter. Each exception in `tools/publication-exceptions.json` covers one reviewed blob and the digest of the matched value. Any new blob is scanned independently.
