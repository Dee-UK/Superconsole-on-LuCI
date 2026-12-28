# Native power-domain consumer preparation — B-HRD-01 / B-KRN-03…07

The exact retained MT6890 `mtk-scpsys-bringup.c` exists but is **not selected by
Kbuild** in Y5 memory.1/power.1. Read-only inspection of retained ba54 found only
`drivers/clk/mediatek/clk-bringup.o`; the same-named `bring_up_probe` symbol in
System.map belongs to the clock driver. It cannot prove a power consumer bound.
The DT correction in power.1 is valid but does not create a runtime PM hold.
Firmware admission was and remains refused. MT6990 has no such source in its
current common composition; do not duplicate a SoC driver or claim shared binary
equivalence from a similar node name.

This opt-in exact-source transformation prepares the existing native consumer for
future engineering: propagate resume errno/defer, use `pm_runtime_resume_and_get`
to unwind the failed usage increment, retain one successful lifetime reference,
and release/disable at detach using the native void remove API. Release failures
are logged, not silently converted into a successful power transition. The actual
probe/remove bodies pass 241 modeled lifecycle cases under ASan/UBSan and four
unsafe mutations are refused. A separate direct native object/API build kind is
provided; direct object compilation is not Kbuild selection, a full kernel link,
genpd sequencing proof or electrical qualification.

No Makefile/Kconfig, board profile or frozen cohort is enabled by this packet.
Automatically enabling this driver would bind **all** matching inherited DT nodes,
changing power-domain behavior. Future board qualification must first inventory
those consumers, establish whether native functional devices can own each domain,
and explicitly select any required lifetime holds. Prefer complete native consumer
bindings over perpetuating bring-up helpers. There is no userspace power script,
forced-success path or bypass of mandatory power initialization.

Native API job `e5-250ma-power-consumer-compile-20261129t023239z-b4ab` now
passes both direct object modes with zero warnings; all 12 outputs and the archive
manifest were independently retrieved and verified from NAS. Failed first job
`…022945z-d4ae` remains protected; it exposed a missing explicit platform API
header in the unselected source, corrected without suppression. The successful
workspace was automatically reclaimed only after archive verification; the source
and exact tool snapshots are in CAS. No new pin or cohort is needed for this proof.

## Selected native consumer (new, default off)

`prepare-native.py` composes one owned `mtk-genpd-consumer.c` in the native
pmdomain directory for MT6890 and MT6990. Both family Kbuild preimages and every
owned source fragment are pinned. `CONFIG_MTK_GENPD_CONSUMER` is a default-off
bool. This does not select the old uncompiled donor helper. The same checked
probe/remove lifecycle retains one native runtime-PM reference while bound;
missing domain, defer and power-on errors propagate. Release errors remain visible.

Y5's separate storage candidate selects only `/clkao/bring-up-pd-msdc` (domain 10)
under its observed `simple-bus` parent. Four inherited SGMII helper nodes are
explicitly disabled; functional MAC/PHY consumers retain their own native links.
`check-selection.py` refuses unexpected or missing helpers, enabled inherited
nodes, wrong domain IDs, unpopulated parent buses and absent linked OF matches.
It never powers hardware. Runtime probe success, actual eMMC I/O, suspend/context
retention and hardware qualification remain independent gates. No global
`genpd_ignore_unused`, fabricated acknowledgment, or userspace startup service.

Interface decision: old donor model receipts remain v1 byte-compatible. Explicit
`--native-reference` produces v2 identifying the owned source and Kbuild change.
`domain-retention-selection-v1.schema.json` defines declarative selection;
`native-of-match-v2.schema.json` defines the explicit fixed-driver match proof.
The latter permits null `.data` only for this deliberately selected fixed-driver
mode. Default MMC admission remains strict v1 and still requires match data.
