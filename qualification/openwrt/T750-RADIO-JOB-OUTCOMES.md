# T750 radio operation visibility — 1 December 2026

Observed on candidate5.3: a completed LTE cell-list request was presented as
`verified` even though the worker reported only SDK acknowledgement. The saved
lock state is application request history, not an independent modem readback.
The owner's reported ineffective EARFCN3725/PCI111 lock remains unqualified;
neither signal strength nor SDK acceptance establishes that the lock took effect.
Private request/reply evidence is retained in the existing candidate5.3 trial
directory. No lock was replayed or cleared during this investigation.

The existing v3 outcome vocabulary is unchanged. The common RPC facade now defaults
an unstated successful worker outcome to `acknowledged`; an explicit worker verdict
is preserved and worker failure always wins. The T750 capability no longer advertises
cell-lock readback. Existing asynchronous operations emit submitted, started,
finished, start-failed and interrupted events through native syslog. Events contain
bounded job/kind/outcome/error-code fields, without request bodies, modem replies,
commands or unit identifiers. The original private operation record remains intact.

Observed source checks: the real plugin on the retained native ucode runtime passes
18 checks, including acknowledgement versus verified and failure precedence. Six
host Lua checks exercise the real log formatter's outcomes, field bounds, newline
sanitisation and exclusion of private content. The T750 Go provider tests pass.
Native APK/image qualification and device observation of these new events follow;
the running candidate5.3 is unchanged. The package-manager repository failures are
a separate open distribution defect; this radio change does not claim to log them.

This is a B-RAD-09/B-CORE-01 correction, not a new job framework or a new cell-lock
implementation. Effective lock qualification still requires an authorised modem
trial and an observed serving-cell result.
