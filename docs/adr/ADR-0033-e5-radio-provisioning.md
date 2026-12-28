# ADR-0033 · Complete E5 radio setup on OpenWrt A

Status: Proposed

Owner: E5 installer maintainers

## Evidence

The supported E5-250MA stock B release permits the initial 352 inputs
to be verified over SSH. It denies stock SSH reads of atcid and
ql_ril_service. On 27 December 2026 the development E5 booted an initial
OpenWrt image with these two programs omitted and the radio disabled.
Ethernet, SSH and boot acknowledgement worked. The verified OpenWrt
kernel exposed B read-only. Both programs matched the pinned factory
and output digests. The radio supervisor reported ready. A subsequent
boot of B retained the original SSH identity, authorized keys and web
files. The trial had no SIM.

## Decision

Keep the recovery-preserving path explicit in the universal installer.
For a fresh installation start on the supported stock B with existing
SSH access. Install only on A. After boot acknowledgement, let the
installer reconnect to the new pinned SSH identity. Prepare the two
radio programs on the E5 from the read-only factory image and detach
it before provisioning A's overlay. Verify the output pair before
enabling radio. Leave stock settings, services and SSH untouched.

The stock check covers the initial image only. An interrupted second
stage can be retried over Ethernet using --finish-e5. A factory reset
of A loses the overlay copies. Other models and the legacy E5 installation
path remain separate. See the [installer guide](../../tools/installer/E5-KEEP-STOCK.txt).
