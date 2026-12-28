# MC7510 userspace root admission reconciliation

5 December 2026. The r12 app is signed and staged inactive; that fact alone does
not qualify its originally prepared root0.6.1 for deployment. Its PROFILE still
declares version0.5.14 and retained bootstrap source83a6, while the capsule says
0.6.1/source18aa. Existing host preparation and runtime profile checks correctly
refuse this combination. Do not weaken those checks or write the active B slot.

The derived0.6.2 build changes only PROFILE and bootstrap public authority. It
retains all application, owner, kernel-facing code and bootstrap runner bytes.
The new composition revision identifies this repository's reviewed recipe and
public configuration; `retained_runner_source` explicitly preserves the original
bootstrap code provenance83a6e1f700ce1a642895208b254706702378e05f and runner
0c7cb3779dae7fc26907c9cb4178da2484d73a9d0f3680475858fa696e4b44ab.
Kit, PROFILE and capsule composition revisions must match. App and owner manifest
bindings remain exact. No new kernel or modem provider is built.

The bootstrap authority contains the owner-approved development35cb publisher
and retained40cf publisher, independently fingerprinted. The existing application
trust API enrollment is separate; no private signing key enters an image or kit.
The host preparation adapter accepts an explicit hash-pinned public authority
instead of assuming the old repository's default key. It retains fixed-Home,
stock-A, device/source/profile, manifest and signature admission. Retain private
rollback state on the device; its host receipt contains only digest and size.

Retained host tool/source inputs are read-only Git objects, not another active
repository or build environment. The original preparation script is Git blob
dec7704fccf0e74fbd431a55ed80b26bffbc2aba, SHA256
83a3cfb2ccc8cd6d43ea6974df5b891d81ad568494c5e4093ed30ddfdd2ecf69.
The existing controller/Lima environment runs the derived-root recipe with a
closed bundle of its already installed squashfs tools and the common SDK's
fakeroot. Complete output image readback checks every node; only the two declared
metadata paths may differ from the authenticated0.6.1 source image.

An existing committed bootstrap transaction is not automatically disposable.
Preserve its authenticated generation with the matching accepted rollback root;
never call recover merely to clear a directory or overwrite an old journal.
Retirement requires the existing stock-A recovery, terminal-state and idle-owner
checks, preserves current private authentication/configuration, and leaves a
fresh preparation to snapshot current state. Until this lifecycle is admitted,
do not arm a candidate. Record observed operation receipts in the standing
MC7510 issue and keep raw unit data private.
