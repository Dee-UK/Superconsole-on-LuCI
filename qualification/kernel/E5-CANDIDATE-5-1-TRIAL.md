# E5 candidate 5.1 hardware trial — 30 November 2026

Codex, SC-KERNEL / SC-INTEGRATION / SC-RADIO / SC-PRODUCT.
Owner authorised the exact candidate5.1 A/R/B/C/D/E/F request with “Proceed”,
performed the control-round power cycle, confirmed physical fan motion and moved
the Ethernet cable between the two sockets. Separate PPE activation, boot-success
acknowledgement and Wi-Fi transmission trials were not performed.

## Observed outcome

**KR-13 boot failure resolved on this unit.** LK accepted the signed combined.2
image; SSPM initialised with base/share/used sizes matching the corrected memory
contract. NAND registered all50 PMT partitions, including mtd29. UBI attached
rootfs_a with256 good PEBs, zero bad/corrupted PEBs and80 reserved PEBs. The static
root and persistent UBIFS overlay mounted. The native `boot-success51` provider
is present. Its consumer reports eligible, disarmed, all five milestones met;
the protected provider was not opened and no acknowledgement write was made.

Runtime kernel notes match the frozen combined.2 expectation
`c9b8210c2ab59469646cc1eb4ca364d290cd4fb01bff80e0a15e467426dce520`.
Four independent read-only misc records agree: slotA preferred, retry1. StockB
was verified unchanged after the control write and after candidate installation.
The unchanged installer verified the static root, full boot partition and all
four retry records before the first candidate reboot.

**Ethernet needs an integration correction.** The running driver registers MAC1
before MAC0, assigning `eth0` to the DSA conduit and `eth1` to the direct MAC.
`lan1@eth0` is observed. The image instead bridges `eth0 lan1`, following its
declared opposite naming. This prevented initial management access. Within the
approved stepE, native UCI overlay configuration was backed up and corrected to
bridge `eth1 lan1`, with explicit related user/conduit identity settings. After
link settling, SSH worked on each physical socket. The switch socket reports
lan1/PHY0,1000Mb/s full duplex; the CPU link is2500base-x. Three LAN pings passed
and a512KiB payload matched byte-for-byte in both directions over SSH through
lan1. These results use the recorded corrected overlay, **not the original image
defaults**. VLAN/isolation/MTU/load qualification remains open under B-KRN-08.

**Fan is physically running; automatic regulation failed safely.** Five expected
zones are enabled and linked to the fan, with valid approximately40–45C readings.
Idle readings remained approximately40–43C at ten minutes. PWM255/state2 persists;
no RAM fan watcher or vendor fan process was applied. Both the compiled DT and
captured post-LK DT show each new cooling-map trip phandle one behind its intended
trip. Only five of ten required map bindings exist, so the existing incomplete-
binding fault floor correctly retains maximum demand. Native cooling-map source
correction and another approved trial remain under B-HW-E5-12; physical motion
does not qualify the automatic curve or reliable starts at minimum duty.

**Cellular connectivity passed from the router.** With the already-inserted SIM,
netifd brought WAN up with an IPv4 address/default route. Three Internet ICMP
requests succeeded and DNS resolution returned answers. LAN-to-cellular NAT and
hardware acceleration were not tested. Native PPE stayed disabled with zero
accepted/active flows. Its diagnostics report MED readiness false, one timeout
and a latched MED fault; root cause is unverified and remains B-PPE-05 work.

**Radio UI is not accepted.** The owner's screenshot shows registration/operator
and NR band information but missing serving-cell and RF measurements, including
RSRP/RSRQ/SINR. The owner explicitly confirms that the web UI was not supplied
the expected data. This is an unresolved product defect, independently of the
successful connectivity checks; no end-to-end telemetry acceptance is claimed.
Connectivity tests did not exercise this path. The follow-up SSH
attempt to capture radio/API responses timed out after the owner was advised to
power off/remove the SIM. Do not infer a provider, API or UI root cause from the
screenshot. Trace the complete data path under B-UI-01 / B-RAD-05 at the next
available read-only session; retain the screenshot privately for comparison.

Both MT7915 drivers probed after native per-unit calibration firmware fallback
from read-only nvcfg. No Wi-Fi transmission qualification. The inherited scpsys
ETH power-ack WARN (KR-09), gpio-keys code6/EINVAL and unused PCIe host link-down
also occur in the preserved candidate4 rollback boot log. Keep their existing
backlog scope; they are not newly established combined.2 regressions.

## Final observed state and preservation

Candidate5.1 with the described UCI trial correction, retry1, native fan at255,
boot-success disarmed, PPE off. The existing development SSH public key was
restored through UART; the new RAM/control and candidate host keys were each
pinned from direct UART. WAN was then stopped with normal `ifdown wan`, its
down state verified and storage synced for the owner's SIM removal. Owner was
advised to power off and leave the unit off; actual subsequent power state is
unverified. No further reboot is planned. A later power-on increments LK retry;
recheck the budget before another trial. The power cycle already authorised for
this control round is not a standing permission for further deployment.

Private local evidence:
`~/SuperConsole/scratch/e5-trial-c5-1-20261130T164011Z/`.
Original current candidate4 boot/rootfs backups were read three times identically,
archived and independently NAS rehashed before installation. Their existing
receipt remains `nas-backups-verified.private.json` in that directory.

Private NAS trial archive:
`sc-archive:/srv/superconsole/private/e5-250ma/trials/platform-alpha-5-1-20261130T164011Z/trial-evidence.private.tar.gz`.
SHA256 `efd04b2c20bb6799bade502bbb1a2fdb232304b16bd296110c0509b778638acb`,
602017 bytes,122 files; independent NAS rehash matches and archive is write-protected.
It includes UART/control/install/readback logs, post-LK DT, runtime notes,
private identity/configuration records, sensor/counter evidence and owner screenshot.
Raw material and individual unit identities stay outside Git.

All frozen cohorts and candidate5/5.1 release artifacts remain unchanged. The
next deliverable is a separately identified corrective development cohort using
native MAC-ID registration ordering and correctly linked standard cooling maps.
Source regressions must reject the observed wrong order/trip references. Preserve
swconfig's established order and the optional-provider NAND correction. WED stays
parked. Reuse existing distribution/package/assembly tools; no new recovery
allow-list or candidate-specific assurance framework is required.

## Corrective source implementation

The maintained DSA composition now registers MACs in DT-ID order when native DSA
is selected; its non-DSA build preserves the vendor descending order. This makes
MAC0/direct `eth0` and MAC1/conduit `eth1` agree with the existing declarative
OpenWrt roles. The actual registration-loop header is compiled/exercised for both
selections alongside the existing native tag/MDIO regressions. Exact DSA and
native-PPE prepared-source pins were updated; the swconfig pins are unchanged.

The ten combined-board cooling-map references now resolve to their intended
same-zone55/65C trips. The standalone native-thermal board contract already has
correct references and remains unchanged: the defect was introduced when the
combined DT assigned new trip phandles without moving their map references.
The existing common board-DT admission now validates those standard references;
it rejects the actual captured post-LK DT. Tests cover the observed off-by-one,
missing/dangling/cooler/cross-zone references and both maintained cooling profiles.
No new input format, extra runtime guard or userspace fan loop was introduced.
Frozen cohorts, their source archives and original trial images remain unchanged.
Full compilation and a new hardware trial are distinct subsequent gates.

Radio follow-up, observed offline: the shipped SquashFS `model.js` is byte-identical
to the reviewed source (SHA256
`a5d6c9e987d6d519db2df95217c9cd837101d057111461eb0b28268855d55f2d`).
The actual installed radio ELF contains T750 status's `contract=2` assignment;
binary SHA256 `caf86e20375a230ade56aafe524b03c6bfc337001d76ec8a25a8a93fa5205096`.
Thus the prior telemetry format correction atfbe0d46 is present in these shipped
artifacts. Do not reimplement it. Browser caching is a possible explanation,
not an established cause: compare the live RPC payload, browser-loaded resource
and an uncached render when the unit is next available. Local inspection receipt
and disassembly are in the private trial directory, separate from the earlier
immutable hardware archive. No new device contact succeeded after teardown.
