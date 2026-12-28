# Common selectable kernel features

Edition8 (`catalogue-v8.json`) adds optional `stepper-motor` using the same common
GPIO phase driver for MT6890 and MT6990. It declares API v1, exact-cohort module
requirements and board/mechanical qualification gaps. No profile selects it;
the E5 fragment remains disabled. Catalogue7 and all frozen consumers are unchanged.
See `qualification/kernel/E5-ANTENNA-MOTOR.md` and B-HW-E5-06.

This catalogue serves MT6890 and MT6990. Device profiles select features; SoC
implementations map them to kernel components. Drivers, matching cfg80211/mac80211,
module dependencies and firmware compatibility are SC-KERNEL responsibilities.
SC-OWRT packages the supplied cohort and integrates standard userspace consumers;
it must not independently choose a different wireless driver or module build.

`feature-manifest.py` resolves the actual effective configuration and exact module
cohort. Each component is built-in, modular or not-selected; a profile may explicitly
identify unsupported hardware. Missing evidence is never labelled unsupported.
Transitive module requirements include exact paths/hashes. Requested selections
and compiled state are distinct, exposing inherited config drift and unfinished
features rather than hiding them. Configuration readiness is separate from firmware
inventory completeness, DT bindings, hardware capability and hardware qualification.
The initial profiles express intent; existing broad reference configs still need
controlled feature-fragment reconciliation before becoming release configurations.

E5 selects the complete cfg80211/mac80211/MT7915 kernel path. ER701 selects its
preserved cfg80211/mac80211 subset; no fitted-radio driver is invented. Y5 selects
neither wireless layer. Wireless firmware names identify driver requirements, not
verified firmware payloads. MT7916 variants and EEPROM/calibration fallbacks remain
part of the inventory closure before firmware assembly. Regulatory database/signature
compatibility also requires verification. Empty .modinfo firmware tags are insufficient.

Fan control is a common cooling feature. E5 requires it, but the preserved config
has neither pwm-fan nor gpio-fan selected. Heritage E5-CELLULAR-PACKET explicitly
records fan control as unfinished. PWM providers alone do not prove a fitted fan
binding. Both possible mechanisms are pending until the board electrical/DT contract
identifies the correct one; no GPIO, polarity, duty or temperature threshold is guessed.
Recovery and native PPE similarly remain explicit unresolved integration requirements.


## Alternative implementations (descriptor schema 3)

The common `ethernet-switch` feature has explicit SoC implementations. A selected
profile must name one supported `implementation`; `preferred-implementation` is
strategic direction, never an implicit build selection. E5 selects
`swconfig-mt753x` for Platform Alpha under the owner's 27-Nov decision, preserving
integration.4's working configuration. DSA (`dsa-mt7530`) remains preferred. MT6890
DSA is an unqualified migration candidate; MT6990 uses its own DSA implementation.
Y5 leaves switching unselected. Neither option creates a device-specific
SuperConsole switching path.

The resolver records the chosen and available implementations, actual component
states, exact module closure and implementation-specific userspace requirements.
It refuses competing controller providers. An unselected feature checks all its
providers for compiled drift. Native OpenWrt profiles select only the API/tools
required by their chosen implementation; swconfig is not a universal dependency.
E5 DSA conversion and qualification is B-KRN-08, independent of first Alpha.

The outer cohort contract remains v2; its nested feature descriptor advances to
schema 3 for explicit alternatives. Descriptors 1/2 and all accepted cohorts remain
readable and immutable. A new metadata cohort may describe existing payload bytes
with compiler and publisher provenance kept separate; it is not a new kernel build
or hardware qualification. See ADR-0018 and contracts/README.md.


## Front-panel features

Simple `leds-gpio` channels, `leds-multicolor` class support,
`leds-group-multicolor` grouping, serial RGB `led-strip` controllers and
`numeric-display` controllers are separate reusable capabilities. A class framework
is not proof of a bound controller. Additive catalogue IDs use descriptor schema 3;
each profile explicitly selects them. Version 1 `board-contracts.front-panel`
records fitment, bindings, uncertainties and userspace ownership. Accepted cohort
manifests are unchanged; new metadata must retain compiler/publisher provenance.

The [preserved evidence](../../../../qualification/kernel/front-panel-evidence.json)
links E5's stock ring daemon to SPI0 chip-select 0, with 27 configured RGB pixels.
Its encoded waveform suggests a WS2812-style chain; exact chip/wiring remain
unverified. Y5's preserved stock-module analysis identifies a TM1646 two-digit
panel on GPIO102/104, overlapping inherited LCD claims. Native controller drivers
and exclusive board bindings remain pending. GPIO status channels already have a
native LED route; physical grouping must be proven before multicolor grouping.
Reset damage on one Y5 unit is not a board capability limitation.

LED colours, cellular state, animation, display values and button press-duration
behaviour belong to standard OpenWrt/common product policy. Native bindings expose
mechanisms and safe limits, without a board-specific SuperConsole GPIO/SPI daemon.
Optional front-panel gaps stay in the common programme backlog (K3–K7 and existing
B-HW peripheral records); they do not interrupt builds or block first Alpha.

A feature implementation may declare `selection-symbols` for its consumer drivers.
Shared prerequisites remain visible as built-in/modular components, but do not
select hardware on their own. For example, an enabled SoC PWM provider does not
select a fan when SENSORS_PWM_FAN is disabled. Selected features still require all
components; unselected/unsupported features may not hide an enabled consumer.
This is an additive descriptor-schema-3 clarification, with producer/consumer
checks. Historical build-time metadata remains immutable; a post-build description
records its own publisher commit and catalogue hash against unchanged artifacts.

MT7996-family support is a new selectable capability using the existing schema-3
fields and shared-prerequisite `selection-symbols` semantics. MT76/connac libraries
can serve MT7915 or MT7996 without selecting the other consumer. All accepted
modern device profiles leave the new driver unselected; software candidates opt
in through an identified overlay. In-tree source/PCI/firmware facts are pinned
in `common-mt7996-source-20261127.json`; generic EVB names do not identify fitted
radio silicon. Firmware program inventory is explicitly unqualified and generic
EEPROM defaults are not release calibration. OpenWrt consumes the complete exact
kernel stack/modules through the cohort, without rebuilding it independently.

Frozen Alpha's manifest, lock, profile and captured feature inventory remain
unchanged. Frozen profiles belong to their recorded catalogue/generator input;
new catalogue features never silently regenerate a frozen integration target.
The current verifier still admits all 55 original Alpha artifacts unchanged.

## Catalogue edition 2: native power-domain retention

`catalogue-v2.json` is an additive, separately hashed edition of descriptor schema
3. It retains every edition-1 feature unchanged and adds `power-domain-retention`
for both modern SoCs. Existing catalogue/profile/generator defaults stay unchanged
for frozen cohort replay. New profiles select all 39 features and pass the explicit
`feature-manifest.py --catalogue` input; the generated schema-3 descriptor records
that catalogue's digest. Omitted selections fail closed.

PM/genpd/SCPSYS prerequisites alone never select a lifetime consumer. An active
`CONFIG_MTK_GENPD_CONSUMER` cannot be hidden by not-selected or unsupported choices.
The native consumer has no firmware or userspace service requirement. Its DT
selection and system-sleep limitation are explicit board/runtime contracts.

## Catalogue edition 3: native radio bus closure

`catalogue-v3.json` retains edition 2 and adds the MT6890 PCIe host component to
the MT7915 implementation. New consumers must package the matching
`pcie_mediatek_colgin` module as part of the radio requirement even though it is
not an ELF dependency of mt7915e. Hardware enumeration precedes driver probe.
The MT7915 selection symbol still identifies the radio consumer; a shared PCIe
host does not select wireless hardware by itself. Descriptor schema remains 3;
all earlier catalogues, frozen profiles and cohorts remain unchanged. New E5
cellular candidates explicitly select this edition and all 39 feature IDs.
