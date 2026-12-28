# K3 power and clock boundaries

Observed: 90 explicit persistent94 provider source/header inputs are pinned in
`power-source.lock.json`. These include FG370-derived clock, interconnect,
SPMI/PMIF, DVFSRC and regulator inputs plus the retained secondary MT6330 provider.
This is not a complete-tree inventory or proof of runtime provider binding.

The common ICC zero-initial-vote correction is retained byte-identically: native
ICC's zero get_bw does not itself apply a zero request. The actual provider block
passed compiled fixtures for zero/nonzero initial votes and both aggregate/set
failure paths. No register, voltage, OPP, regulator descriptor or clock table is
changed by this packet.

The E5 Linux-owned DVFSRC hardware initializer previously matched only the common
SoC compatible. It now also requires the E5 root compatible. E5 retains its stock
initializer; Y5 retains firmware-owned initialization pending full Y5 composition.
The actual conditional passed E5 enabled/disabled, Y5, unknown-board and wrong-IP
fixtures. This tests selection, not hardware initialization or power sequencing.

The primary MT6330 and secondary MT6330-P remain separate providers with their
original regulator names and bindings. Do not substitute a secondary rail table
for the primary PMIC. Full board DT/regulator consumer closure remains open.

The independent `repair-clock-debug.py` quality step rejects NULL lookup names,
returns ENOENT instead of success for absent clocks, and copies the actual SPM
snapshot values. Its compiled actual-source fixture checks NULL/missing/present
lookup, no invalid clock operation, and available/unavailable snapshot sources.
The first fixture extraction attempt failed before compilation; the extractor
was corrected and the fixture then passed. No warning suppression is introduced.
The snapshot correction matches the intent recorded in heritage Y5 adapt-09 at
`9bf82cd0833300342f9e3eaae27d86da01082897`; no heritage file is imported.

Pending: both board compiler gates, effective configuration/DT review, suspend,
idle, thermal load and rail sequencing on hardware. No hardware operation occurs.
