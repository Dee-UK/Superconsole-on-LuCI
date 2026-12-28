# ADR-0030 · Historical ER701 reachability target

Status: Reviewed under the existing exact publication process

Owner: Principal

## Evidence

The only finding in nsmith1979’s trial 2 record at 5f06e00a is the public Cloudflare
resolver used as a ping destination. The line describes web access failing
while the probe succeeded. It contains no assigned subscriber or device address.

## Decision

Retain the original evidence. Pin this one value digest to blob
`2e7bc824ea3022129045ff5e3f9f9139942b6b6b`. Every edit gets a fresh scan.
Remove the pin when that blob leaves publication history.

## Account labels

The owner requested account labels in the current project records.
The reviewed copy of the trial record has blob `e22edacd569762b470c657c197c6778079b7d14b`.
Only the session, attribution and reporter label changed. The public
resolver and measurement are unchanged. Limit this review to that blob
and the original value digest. Retire each pin with its blob.
