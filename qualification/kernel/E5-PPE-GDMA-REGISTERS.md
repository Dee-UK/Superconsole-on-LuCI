# E5 candidate5.2 — native PPE register-selection fault

30 November2026, Codex / B-PPE-05. Preserve combined.3 and all earlier frozen
cohorts. This correction does not establish hardware forwarding.

## Observed hardware result

The owner authorised the exact signed candidate5.2 and the gated three-mode
IPv4 TCP/NAT comparison, and confirmed physical fan operation at native30% duty.
SSPM,50PMT partitions, root/overlay, declared DSA roles and all ten native fan
bindings passed the initial checks. The corrected MED mapping is ready and
consumes descriptors without timeouts, invalid indices or a latched fault.

Software-only forwarding passed exact bidirectional TCP echo and source NAT.
Software flow offload passed the same payload test with an actual conntrack
`OFFLOAD` flag and no native hardware entries/counters. The successful comparison
used bounded32KiB requests through one interface-bound IPv4/TLS connection per
mode to a public HTTP echo service. Larger preliminary requests encountered
service/request-format errors and are retained as unsuccessful harness attempts;
they are not claimed as mode results or performance measurements.

With native nftables hardware flow offload selected, the first eligible connection
triggered a kernel paging fault in `mtk_r32`, called from
`sc_native_ethernet_validate_route` in `nf_ft_offload_add`. The worker exited with
interrupts disabled while holding the Ethernet page lock. Subsequent Ethernet
transmit blocked on that lock, and LAN SSH became unavailable. The standard
UART-issued fw4 disable/reload also blocked. Hardware forwarding/counter
qualification and clean software fallback therefore **failed**; an offload flag
does not override this result. No hardware packet-count success is claimed.

The owner performed the requested recovery power cycle. Fresh read-only recovery
reads confirm the unchanged candidate5.2 boot, stock B and four identical retry1
records. The unit is parked in the RAM agent pending the recovery-maintenance
approval requested after automatic review rejected its boot-A write. No recovery
partition write has occurred. The complete failure bundle is preserved locally;
its broader private NAS upload also awaits the explicitly requested approval.

## Root cause and bounded correction

The actual retained BSP header defines the GDMA register macro without grouping
its argument. The adapter supplied `port - 1`. On the DSA conduit, port2 therefore
expanded as `0x500 + (2 - 1 * 0x1000)`, producing unsigned offset`0xfffff502`
instead of`0x1500`. Adding that offset to the observed Ethernet mapping gives
the exact faulting address in the UART trace. This is a C macro integration
defect, not evidence of a PPE silicon failure.

Both validation and route ownership now use one grouped conversion. The common
helper rejects an unaligned or out-of-bank result before taking the page lock
or doing MMIO. It derives its bounds from the two native constant-index register
banks; no candidate/device allow-list or raw-register override is introduced.
The existing host ABI, route ownership, unrelated register fields and software
fallback policy remain unchanged.

The old adapter model replaced the BSP macro with a simpler safely grouped
formula, masking this defect. The existing model now retains the hostile macro
semantics and maps actual register-bank offsets. Native compiler gates also run
it with each family's actual pinned Ethernet header. The unfixed compound
argument is a negative control; a separate check proves invalid offsets return
before lock/MMIO on both authenticated MACs. No new qualification framework.

## Remaining work

Both native object gates and the actual-source sanitizer job pass; the104
artifacts and three manifests were independently NAS read back. The native gates
exercise each actual header, including MT6990's multiline statement expression.
The initial regression portability failures remain recorded and protected. See
`evidence/e5-ppe-gdma-native-20261130.json`.

Complete approved recovery, preserving the installed rootfs/overlay and disabling
hardware offload. Reproduce a separately
versioned corrective E5 cohort and assemble its matching firmware. A new exact
firmware deployment still requires approval. Do not repeat hardware offload on
the frozen failing combined.3 cohort.

The owner's additional UI findings remain open: missing browser RF/cell data,
Data storage shown as unavailable, and Device & Firmware layout. On5.2 the actual
read-only radio RPC contains all signal/serving measurements, and the web-served
model parses them correctly; that does not qualify the owner's browser rendering.
Screenshots contain device identifiers and remain private.

Additional observed image fact: the installed native LuCI runtime derives its
module URL cache token from the APK database mtime, and the reproduced image
stamps that database with the common source epoch. This can reuse an asset URL
across different firmware contents. It is a cache-invalidation risk consistent
with the browser showing v3 labels while the actual RPC/served model support v2;
it is not yet proof of the owner browser's loaded module. Trace the actual browser
input/loaded source after recovery before declaring the missing RF data resolved.
