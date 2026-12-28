# ADR-0029 · T750 helper ownership

Status: Implemented

Owner: Common product

## Evidence

The native T750 backend is the source of the Quectel SDK helpers shared by
RG500L and RG600L. Eight earlier copies were identical. The packaged config
and snapshot workers supersede two older variants. Keep the unshipped SMS
receiver beside its headers without enabling it.

## Decision

Retire the standalone first-read installer, test and rollback experiment
from the active source. It had no build or installed caller. Its exact files
remain at dbb1efe4. Signed APK admission and existing device recovery remain
unchanged. The import inventory records the original hashes.
