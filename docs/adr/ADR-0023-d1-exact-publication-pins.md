# ADR-0023: D1 exact publication pins for completed product integration

- **Status:** Accepted by owner, 30 November2026; conditional review completed
- **Owner:** Codex, publication/integration continuation
- **Scope:** Exactly30 reviewed blob/kind/matched-text-hash tuples, no pattern exclusions

## Evidence and authorization

The owner explicitly authorized D1 for the30 entries in the previously prepared
review packet, conditional on confirming non-sensitive upstream content,
placeholders, graphics or documentation references. Packet SHA-256:
`510e8ca6219a85bb37b29bcd4d505a345aa66da500f18d791bd4ad6d5d918d99`.
It identifies sourceeb619d2; every pinned blob is also reachable from completed
integration snapshot3c02bfd.

Observed direct Git-blob review confirmed all30 distinct tuples and their text
hashes. Every occurrence was checked in context:22 matches occur inside SVG path
data,3 in preserved upstream copyright credits,4 in static LuCI documentation or
placeholder assignments and1 in an ETSI section reference in a source comment.
None is a captured appliance address, credential, factory record or private key.
Only hashes and context descriptions enter the exception file; matched text is
not copied into this decision.

## Decision

Append exactly those30 entries through the existing schema1 exception mechanism.
Preserve all16 prior entries, the publication scanner and pre-push hooks unchanged.
An exception remains bound to the immutable blob, match kind and exact text hash;
it does not exempt a path, author, domain, file type, future file version or any
other value. Normal full-history publication and integration checks still apply.

Observed existing publication-scope suite:9 tests pass, including full ancestry,
unsafe non-HEAD refs, combined branch/main pushes and refusal before later checks.
The full integrated publication check remains required before publishing.

Observed integration review of completed source3c02bfd against mainea439e0:
only the two handover documents required conflict resolution. All719 existing
kernel/framework and device kernel-lock files retain their exact bytes/modes;
all443 existing catalogue entries are retained exactly. All164 nonconflicting
incoming files retain the source snapshot's exact bytes/modes. The merged
distribution suite and242 simulator UI checks pass. Existing builds efa0 and
signing9581 are reused; no replacement build or device operation was initiated.

## Removal and boundaries

Changed source blobs receive no automatic exemption. Any further findings require
ordinary review and their applicable authorization; this decision grants no broad
waiver. Reuse completed builds and artifacts. This decision authorizes publication
of reviewed source, not firmware installation, device configuration, reboot,
boot-success arming, RF transmission or any other hardware operation.
