# Owned T830 transport workers

This package builds the project-owned observer, session, fixed telemetry and
measurement workers from `IMP-0042` source. It excludes the heritage modem
initializer, namespace/admission wrapper and device UI. Linux interfaces,
addresses, routes, DNS and firewall ownership remain with native netifd/radiod.

`ABI.json` pins 14 compile-only headers derived from the already retained SDK.
Their exact hashes are checked before compilation. No vendor header or library
is installed. The runtime supplies the unit firmware's compatible MIPC library;
this source import does not qualify a different firmware or substitute E5/Y5
libraries. Keep the artifacts private under the existing licence/OD-14 boundary.

The runtime adapters must explicitly select these workers and make them visible
inside their declared runtime namespace. No copied binary or development path is
a product fallback. That startup/namespace reconciliation is separate from the
worker package; this package is not selected by an ER701 image yet.

`tests/check.py` runs the actual C workers and synthetic libraries with ASan and
UBSan in the existing SDK environment. It never opens a modem or executes a
vendor library. Source compilation and synthetic success are not hardware
acceptance. Preserve nsmith1979's running endurance trial.

The working builder's seven header pins match the curated SDK input exactly.
The observer keeps the same API-reference hash (`5d71d696…`) through its build
flag; the C files remain byte-identical imports. Target ELF checks enforce
AArch64/musl dependency scope and absence of host-network/runtime-management
imports. Actual packaged observer/session `--describe` calls run through the
SDK musl loader without opening the vendor transport.
