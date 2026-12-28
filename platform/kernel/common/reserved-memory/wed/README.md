# Native WED firmware parser bounds

B-HRD-01 / later WED engineering. This is an opt-in common source stage for the
native Ethernet WED MCU parser in the two pinned MT6890/MT6990 source revisions.
It does not select WED or alter any frozen E5, memory, RTL or first PPE cohort.

Both original parsers form trailer/region pointers before checking image sizes.
They also advance the payload pointer after an oversized segment and can copy an
earlier segment before discovering a later invalid destination. The loader reads
trailer fields for logging before invoking the parser, so it needs an early guard.

The shared owned replacement validates integer offsets before forming pointers,
checks cumulative segment lengths by subtraction, requires a mapped destination
with sufficient extent and preflights the complete image before its first MMIO
copy or consumed flag. The second pass preserves the existing shared-region skip
policy. It permits existing trailing payload padding; it adds no signing, CRC or
chip-compatibility assertion. Source and native declaration hashes are mandatory.

`check.py` runs the actual owned C under ASan/UBSan with deliberately different
mock type layouts. With `--reference DIR --soc mt6890|mt6990`, it uses the actual
pinned native declarations and verifies the transformed source plus pre-log guard.
Tests cover all short trailer lengths and region counts, unaligned metadata,
cumulative bounds, a bad second segment, absent/error/undersized mappings and
shared regions. Mutations removing length, short-image or two-pass checks fail.
The pre-log guard is source-checked, not a simulated complete loader/MCU boot.
Native kernel object/full-link qualification remains a separate gate.

This correction does not qualify WED's global memory-region table ownership,
concurrent controllers, mapping lifetime/size narrowing, boot register bounds,
DMA stop/reset, vendor WED variant or firmware authentication. Those remain in
B-HRD-01 and extended B-PPE-02/04/05 scope. No WED hardware operation is authorised.

The MT6890 reference product intentionally disables WED, so a direct native leaf
compile initially fails on its hidden/stub types before any transformation. The
object recipe exposes the native types with the explicit per-object flag
`-DCONFIG_NET_MEDIATEK_SOC_WED=1` in both baseline and corrected compilations.
Its effective product configuration remains unchanged. This is an API/compiler
experiment, not evidence that the product selects or links a WED provider. MT6990
uses its existing reference selection. All compiler contexts are reported.
