# Developer checks

Routine pushes run the existing architecture and confidentiality/publication checks.
They do not compile the kernel or run unrelated regression suites. These integrity
checks do not grant device access or replace package signature/ABI/recovery checks.

For normal development, run the changed component directly: `go test ./session/...`
from `product/superconsole/radio/engine`, the relevant Python unittest file, or
`node product/superconsole/ui/tests/ui_test.cjs`. Run tests for the behavior changed,
including its callers when an interface changes; no changed-file dispatcher is needed.

At an application integration or release milestone, run `sh tools/test-engine.sh`
and `sh tools/test-contract.sh`, plus the affected core/UI/network checks. The engine
script builds the shipped radio daemon and tests the release packages once. Use
`SC_OPERATOR_TOOL=1 sh tools/test-engine.sh` only for desktop operator changes. `go test -count=1` remains available when fresh execution is warranted.
Private embedded inputs, if missing, are explicitly restored once with
`python3 -I tools/restore-private-inputs.py radio-engine`; ordinary unit tests do not
contact CAS or restore unrelated material.

`sh tools/test-kernel-contracts.sh` is the explicit broad kernel-maintenance regression,
not a prerequisite for application, UI, documentation or routine pushes. During kernel
work, run the affected component check and native compilation; use the broader suite
at a kernel integration milestone. Build admission still verifies the selected cohort,
module ABI, payload integrity and declared compatibility. Hardware acceptance still
requires real boot, LAN/WAN, modem, acceleration and recovery evidence as applicable.

No additional test framework, task runner or approval process is introduced.
