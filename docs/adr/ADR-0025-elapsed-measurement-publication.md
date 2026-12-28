# ADR-0025: Exact elapsed-measurement publication review

- Status: Accepted ordinary source-publication review,1 December2026
- Owner: Codex, delegated programme implementation/integration authority
- Scope: six immutable blob/kind/matched-text-hash tuples; D1 unchanged

## Evidence

The full-history publication scanner identifies six decimal fractions in the
candidate5.3 trial's `echo-elapsed-seconds` measurements as identifier-like numbers.
Direct Git-blob and parsed-JSON review confirms every match lies wholly inside a
numeric elapsed-time field and matches the preserved client measurement. These are
stopwatch durations, not modem identifiers, subscriber data or factory records.
The current summary rounds seconds to three decimal places; original measurements
remain in the private trial evidence and the immutable historical evidence blob.

## Decision

Use the existing exact tuple mechanism for these six reviewed historical matches.
Keep the scanner, pre-push hooks and every prior exception unchanged. This routine
review follows ADR-0024's delegated publication process and does not extend D1's
30-entry decision. No path, numeric pattern or future measurement is exempted.
Normal full-history publication and required regression checks still apply.

## Removal and boundaries

The tuples expire when their blob is no longer reachable from published history.
No raw device evidence or actual identifier is authorised for publication by this
decision. No build environment, firmware or live device operation changes.
