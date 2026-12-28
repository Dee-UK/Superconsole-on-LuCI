# Native generated module-build input, version 1

An ordinary pinned scbuild input may carry generated headers and native Kbuild
helper programs from an exact successful, independently archived kernel cohort.
It reuses the existing pinned source/environment/compiler. This is neither another
build environment nor a controller/scheduler change. The original workspace stays
retained until its separate preservation/release conditions are met.

`verify-module-build-cache.py` requires exact cohort job/source/environment origin,
its independently pinned source-composition receipt, complete source inventory,
every generated input's content/mode, native release header, config and symvers.
A minimal generated context must be present. CRC-enabled MODULES/MODVERSIONS are
mandatory; this is not a workaround for missing legacy vendor generated headers.
The input and origin inventory have separate immutable CAS identities.

The generated context is extracted only into the new controller-owned job. Native
Kbuild may update that job's files. Afterwards, config/symvers and all pinned
module sources must still match. New modules must pass the existing strict CRC,
vermagic and **complete provider-closure** verifier with every matching dependency.
A single external module without its modular providers is refused. No dependency
or archive check is relaxed and no previously failed job becomes successful.

For the first ER701 use, 1711 generated inputs occupy about 4.5 MB. The kernel
source is the existing common-source CAS; unrelated complete kernel objects and
rootfs are not repackaged. Worker definition, immutable source commit and all inputs
remain declared in the scbuild request. Four regression tests reject changed
source/generated data, origin mismatch, incomplete context, unversioned context
and a different generated release. Successful input validation is not new module,
firmware-assembly or hardware admission.
