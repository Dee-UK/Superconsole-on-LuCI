# ADR-0019: exact-build verification for kernels without module CRCs

Status: Accepted — bounded implementation decision under owner-granted integration authority, 27 November 2026.
Owner: Codex / SC-KERNEL. Claude review is a recorded follow-up, not a blocker.

## Evidence

The preserved MT6990 kernel3 config explicitly disables MODVERSIONS. Its 110 modules
and original kernel/config/symvers remain in the pinned successful workspace;
read-only inspection matches the independently archived original image and vmlinux.
These modules cannot truthfully be reported as CRC-verified. Rebuilding merely to
collect them would discard useful accepted evidence and does not restore CRCs.

## Decision

Keep the default common module verifier strict: missing CRC metadata fails. An
explicit effective config disabling MODVERSIONS enables **only** an exact-build
origin mode, requiring an immutable origin inventory that binds every module hash,
the original kernel image, config, symvers, source commit and archive identity.
Check native ARM64 ELF symbol imports and complete provider/dependency closure.
Unresolved strong imports fail; weak imports retain Linux weak-symbol semantics.
Never rewrite modules, invent CRCs or infer compatibility from release/vermagic.

Module verification report version 2 identifies this mode, reports zero verified
CRC imports and separately counts resolved unversioned imports. The outer cohort
contract stays v2; its existing build/artifact/qualification fields bind the origin
artifact and original compilation identity. The artifact verifier additionally
checks those bindings. Historical versioned reports remain readable and unchanged.
The report schema and negative contract tests are part of this implementation.

This permits packaging the exact recovered cohort, not external-module admission,
ABI compatibility with a different build, firmware promotion or hardware deployment.
Stripped firmware metadata remains incomplete. An eventual rebuilt kernel may enable
MODVERSIONS as a separately compiled cohort; no preserved config is silently changed.
