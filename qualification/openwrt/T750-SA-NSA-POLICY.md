# T750 SA/NSA policy recovery — 1 December 2026

B-RAD-09 assessment, with no live modem changes. This extends the existing radio
configuration implementation; it does not create a device-specific UI mode system.

## Observed preserved stock inputs

The retained, read-only Y5 filesystem copy contains the original stock SDK binaries
in `/tmp/y5-release-candidate-r43/root-1/usr/bin/sample_nw` and
`/tmp/y5-release-candidate-r43/root-1/usr/lib/libqlril.so`. Their hashes exactly match
the earlier heritage `claude/y5-r40:docs/NATIVE-RADIO.md` records:

| Input | SHA256 |
|---|---|
| sample_nw | 69c046c7351972be493081d23c694babbf1d33aabe8ef2d3a6b85942a044faf6 |
| libqlril.so | 273c33c7d869f401be48b5cf386588f7ffa1586cfe2cd8fae7281f30fed89ef9 |

The original Lima disk was not started or modified. `debugfs` read the preserved
0400 filesystem copy without write mode. Recovered binaries, extraction receipts
and private disassembly remain under the existing candidate5.3 evidence directory,
in `y5-stock-nsa/`; no proprietary binary or disassembly is imported into Git.

The stock sample exposes **separate** preferred radio/band mode and NR-disable
controls, including both `ql_nw_set_nr_disable_mode` and its getter. Offline
inspection of its actual setter branches and getter dispatch establishes:

| Sample menu choice | Meaning | SDK value |
|---|---|---|
| 0 | Both NSA and SA disabled | 1 |
| 1 | NSA disabled | 3 |
| 2 | SA disabled | 5 |
| 3 | Neither disabled | 7 |

The menu index must not be passed directly to the SDK. At sample address0x405a68
the successful input count leaves1 in the value register for choice0; branches
0x405ac8/0x405af8/0x405ac0 select3/5/7 for choices1/2/3, followed by the setter call
at0x405ad4. The getter call at0x40a5f8 is followed by a 32-bit load and dispatch on
1/3/5/7. The library setter at0x11584 reads a 32-bit argument, not a byte.

The retained E5 SDK library hash
`c751236fcf010ec8d0b8d0bc7b7af55a8995e8bf8643904c8eaecae2ce1e74b4`
also exports both functions. Its setter at0x13064 reads a 32-bit argument and uses
the same internal request identifier as the Y5 library. This is ABI corroboration,
not evidence of a successful E5 mode change or complete response decoding.

## Inference and remaining qualification

LTE + NR radio mode combined with SA-disabled policy5 is the supported SDK route
suggested by the recovered implementation for an NSA-capable selection. It retains
LTE fallback and cannot guarantee an active NR secondary carrier. The exact original
Y5 stock web handler's sequence, persistence and modem effect remain unverified.

The owner independently suggested `AT+E5GOPT=5`. The manufacturer-authored
[Fibocom FM350 manual, section12.2.15](https://tylk.cc/file_dowmload/FM350GL/fibocom_fm350_at_commands_v2.2.pdf#page=159)
documents that command family, with5 selecting option3 and a separate query form
`AT+E5GOPT?`. This corroborates the policy encoding across a related modem family;
it does **not** establish Quectel RG600L/RG500L AT support or prove that these SDK
functions generate this AT command. Neither recovered library contains that literal
string; the inspected SDK path submits an internal request.

The same stock sample's radio-mode setter offers WCDMA-only1, LTE-only3,
NR-only15, LTE+NR19 and WCDMA+LTE+NR21. SuperConsole currently exposes the last
four choices. The extra WCDMA-only choice is not a delivery priority; these five
sample choices do not prove the complete firmware-accepted value range. Preferred
LTE/NR technology is another SDK control, separate from allowed technologies.

## Common provider direction

Across MEIG, Quectel, Fibocom and Qualcomm-based devices, keep one semantic
application contract for allowed technologies, preferred technology and SA/NSA
policy, with provider-declared supported combinations and readback availability.
Discover the actual model/firmware/control interface; a module brand does not
determine its chipset or protocol. Raw SDK/AT values remain inside the provider.
This follows Blueprint section8, rather than replacing the existing radio engine.

Owner clarification1 December: this scope explicitly includes T750/MT6890 and
T830/MT6990, and Quectel, MEIG, Fibocom, ZTE and other manufacturers on MediaTek
and Qualcomm platforms. Retain single-owner radiod and current providers. Offer
the five semantic selections `4G + 5G Auto`, `4G + 5G NSA`, `4G + 5G SA`,
`4G only`, `5G SA only` where independently supported. Permitted RATs, architecture
policy and observed serving technology remain distinct. Reuse the T750 evidence
for its first enhancement; establish T830's actual encoding/readback separately.
PPE qualification has delivery priority. No new architecture audit or service.

Reuse [ModemManager's control-port support](https://modemmanager.org/docs/modemmanager/wwan-device-types/)
where a module is supported; its [supported/current modes API](https://www.freedesktop.org/software/ModemManager/api/latest/gdbus-org.freedesktop.ModemManager1.Modem.html)
already separates allowed and preferred technologies. QMI/MBIM and necessary vendor
AT controls are provider mechanisms. Keep SA/NSA policy separately capability-checked;
generic 5G availability alone does not establish that distinction. Integrated
MediaTek platforms retain their demonstrated SDK/MIPC path until another mechanism
is qualified. This assessment neither installs ModemManager nor introduces another
modem owner; reuse existing per-device integration and one authoritative writer.

Before exposing a common NSA option, extend the existing profile-validated provider
to read both independent controls, preserve both for rollback, and verify both after
apply. Unknown policy readback must remain unknown. Declare provider capability and
offer semantic choices through the existing common UI; no raw command in UI/core,
no assumption that the four RAT modes already encode this policy. A controlled
hardware trial must confirm LTE anchoring/NR NSA, SA exclusion, LTE fallback and
restore. No setter, radio refresh, cell-lock change or modem reset was performed for
this assessment. PPE qualification remains the immediate hardware priority.


## Software implementation —1 December continuation

Observed source implementation retains the current T750 helper, radiod owner and
asynchronous job. The helper reads the NR policy through the recovered 32-bit SDK
ABI, checks the complete original bands/RAT/policy before writing, verifies all
three after apply, and attempts every restoration on failure. Acknowledgement
alone is not verification. Readback failure disables writes instead of assuming
Auto. The existing profile hashes and modem-operation locks remain in force.

The additive contract-v3 revision3 extension supplies `mode_control` revision1,
`mode_policy` revision1 and an opaque configuration revision. The older numeric
RAT fields retain their meaning; older RAT-only requests preserve the independent
NR policy. New clients use the five semantic IDs. Existing legacy settings that
include UMTS or have incompatible NR policy are not silently relabelled. Provider
configuration readback is separate from serving LTE/NR observations and cannot
promise an NR secondary carrier. T830/MT6990 support is **not** claimed from this
T750 evidence; B-RAD-02 must establish its own ABI and response semantics.

Observed focused qualification:33 actual Lua translation/planner cases, including
legacy compatibility, stale/unknown policy and active/inactive band groups; the
same33 cases and6 existing event-privacy cases pass on the existing scbuild VM's
native Lua5.1 runtime.23 actual C transaction fault cases pass with ASan/UBSan,
including setter failure after applying, acknowledged-but-unchanged state and
incomplete rollback.247 common UI checks pass, including semantic choice/revision
transmission, review without setters and unavailable readback. API fixtures pass.
No live SDK call, mode setting, modem restart or firmware installation was made.
Native APK packaging and effective modem qualification remain subsequent steps;
this source is not included in the already signed PPE candidate5.4.

## Bounded upstream reuse assessment

Observed:17 selected files from
[luci-app-5gmodem commit12edff90](https://github.com/fildunsky/luci-app-5gmodem/tree/12edff90c806418dc1f80b04fda6aba8c2ce94ab)
were read offline and each Git blob independently verified. Private receipts and
selected files are in `scratch/radio-interoperability-20261201`. Its FG360 mapping
queries E5GOPT separately from permitted RATs; the FM350 RAT values differ from
our T750 SDK values. Its Quectel profiles distinguish older and newer command
families; MEIG and Qualcomm profiles use other commands. Those facts support
model/firmware-specific translation under one functional contract. Its `mt60`
web profile is not proof of a T750 or T830 native ABI. No upstream source was copied
or executed; the reviewed package is GPLv3 and this backend remains GPL2-only.

Reuse [ModemManager's allowed/preferred RAT model](https://www.freedesktop.org/software/ModemManager/api/latest/gdbus-org.freedesktop.ModemManager1.Modem.html)
and supported-control-port probing patterns. Use
[libqmi's system-selection API](https://freedesktop.org/software/libqmi/libqmi-glib/latest/struct.MessageNasSetSystemSelectionPreferenceInput.html)
where the actual modem provides equivalent read/write operations: RAT preference
and SA/NSA band preferences are separate fields; band masks alone do not establish
architecture-policy equivalence. libmbim device/service capability and registration
controls are another provider transport where firmware exposes the required
extensions. Generic5G support does not establish all five policies. Keep native
SDK/MIPC for demonstrated integrated MediaTek functionality and advanced features;
keep vendor AT translations for gaps in equivalent standard operations. None of
this assessment installs another modem manager or replaces working providers.


Native SDK packaging observation: initial jobef6c source056ea0a packaged the UI
and theme but failed before the T750 helper, rebuilding luci-lib-jsonc without its
base JSON-C headers. Its full workspace remains protected. The T750 package now
uses the existing heritage package's SDK/runtime-dependency pattern: Lua remains
a build dependency for native radio_flock headers; the other native runtime
requirements remain declared APK dependencies and are supplied by the qualified
image. Distribution dependency selection is unchanged. The existing device package
selects the backend binary variant for the bounded UI/backend APK build. No base
LuCI rewrite, replacement SDK or manual firmware injection is introduced.


Follow-up native SDK job01f1 compiled all seven helper executables, including the
new radio-config, but failed compiling radio_flock because lua.h was absent.
Observed root cause: the stock SDK has toolchain/kernel package definitions but
no base Lua definitions, and the application recipe registered only packages and
LuCI feeds. The recipe now links the already pinned tree's base package directory
as a native SDK feed. This supplies actual Lua build dependencies rather than
copying headers or rebuilding firmware. Job01f1's full workspace stays protected.
The APK disk declaration is conservatively8 GB against observed full-product
peak5.2 GB; the controller's independent free-space reserve is unchanged.


Observed native packaging completion: job58a3 source1ec3486/product918a812 passes
in97 seconds, peak4.3 GB. All13 artifacts and manifest were independently retrieved
and hashed from NAS; both controller and nested APK checksum lists agree. The
T7501.0.0-r9 APK retains all seven runtime requirements, and its two changed Lua
files and common UI0.6.3-r2 JavaScript match reviewed source hashes. Four packages,
152 owned files, zero collisions. The successful workspace was reclaimed only
after archive verification. See
[evidence](evidence/t750-mode-policy-apks-20261201.json).
Kconfig feed diagnostics remain a development SDK follow-up, including duplicate
metadata from nested base/package feeds; no diagnostic-free build is claimed.
The selected packages compile and their content/dependencies pass. No further
firmware rebuild or repeat qualification is needed to prepare a modem trial.
Installation and effective five-mode hardware qualification remain unapproved.

## Owner-operated E5 readback —2 December2026

Observed after the independent RGB.1 light trial: the owner selected4G+5G NSA
through the common product UI. Read-only `get_config` reports RAT mode19, semantic
mode `lte-nr-nsa`, permitted RATs LTE/NR and NSA policy with readback true. The
existing translation derives that semantic tuple from mode19/policy5. Current
serving readback is registered LTE, whereas the preceding read-only status observation was
registered5G SA. This supports effective configuration selection/readback on this
unit; it does not demonstrate an active NSA secondary carrier, all five modes,
persistence across reboot or network-specific EN-DC compatibility.

A strong SA NR cell alone does not establish availability through the selected
LTE NSA anchor. The network adds the NR secondary node under EN-DC according to
its configuration/measurements and supported combinations; see the manufacturer
[Ericsson explanation](https://www.ericsson.com/en/blog/2024/7/data-driven-prioritization-of-5g-nsa-bands).
The reason for the present LTE-only serving state is unproven. No agent mode/band/
lock setter, network reset or traffic trial was performed; preserve the owner's
NSA choice. Private response bodies stay outside Git. T830 remains independently
qualified by its own provider/evidence; no encoding equivalence is inferred.
