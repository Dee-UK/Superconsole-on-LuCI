# ADR-0031 · E5 kernel version in release metadata

Status: Reviewed under the existing exact publication process

Owner: Principal

## Evidence

The principal reviewed the catalogue at 22982004 and 0aa71b53. In each,
the only match is the shortened version of Linux 6.18.44 with MT6890
revision 3 in the E5 kernel description. The distribution job uses those
exact source and recipe commits. Keep both reproducible.

## Decision

The current description uses the full release name. The two historical
entries match only that value digest in those exact blobs. New blobs
receive the full scan. Remove each pin when its blob leaves history.
