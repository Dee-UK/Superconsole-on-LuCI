# MediaTek EDMFAPP reference for T750 and T830

10 December 2026. Research reference for the ordinary native AT interface on UK Livewire B05, MOLY V52.P35. Three application families accept requests: **5, 6 and 20001**. Family 6 implements **19 snapshot queries and two state-changing selectors**. Six unsolicited report types cover topology, signal, errors, mobility and registration. A separate ATP/L4 indication reports a SIM condition under ID 10000.

The results below combine direct inspection of P35 nanoMIPS instructions and matching MDDB definitions, a binary comparison with P33, and a read-only review of the MC7510 AT captures. The investigation covers Cell Survey, radio health, protocol accounting, session history and operator diagnostics as well as Carrier Detail.

- **Observed** means verified in the pinned code, metadata or binary during this review.
- **Recorded** means verified in a previous capture or engineering record. Static implementation does not establish current on-device data availability or timing.
- **Inferred** means the format or behaviour is only partly proved. **Unverified** means the relevant path or value is missing from the evidence.

The top-level dispatcher and selector table describe P35 unless a row specifies another build. The Y5 P44 comparison qualifies individual T750 queries on LTE. E5 coverage is limited to the layouts observed on RG500L.

All command forms below are reference material. The existing modem allowlist and polling cadence remain the production boundaries.

## Product evidence and use

| Evidence | Qualification | Product use |
|---|---|---|
| Static P35 ROM and matching modem database | Request dispatch, argument forwarding, confirmation/event layouts, field order and report controls. P33 shares the reviewed selector tree. | Use the request table for parsing. An implemented handler can return an empty or retained record. |
| Live P35 LTE | Four DL and two UL carriers. Named carrier values, RX paths and directional BLER group sizes matched. Positive secondary UL traffic coexisted with missing layer/modulation/PRB values. | Join current named rows. Preserve unknowns on a transmitting leg. |
| Live P35 NSA | LTE anchor plus two n78 carriers. Serving RSRP/RSRQ scales, per-RAT rate aggregation, NR BLER list shape and DL byte rate calibrated from captures. | Use 6,23 for radio bytes and 6,11 for scheduled rates. Both PDCP instances are unsuitable for NSA traffic accounting. |
| Current, historical and stale | 6,3 identifies current DL and UL membership separately. 6,4 provides named current carrier detail. 6,1 can retain detached NR data, 6,2 can retain released SCC tuples, and 6,11 peaks and 6,14–17 counts may outlive current activity. | Bind detailed rows to the current topology. Keep instantaneous values, maxima and cumulative counters distinct. |
| Event and control | 3, 12 and 18 have both query and event paths. 7, 21 and 24 are event-only. 6,100 changes reporting and 6,20 resets counters. Family 20001 reads can clear state. | Default to native EDMFAPP reads. Engineering controls require a separate operation. |
| Other builds and modes | P38 dispatch and SA data population remain unverified. T750 has distinct event routing. Y5-210MU P44 answered all 19 snapshot selectors in a five-carrier LTE capture. T750 NSA remains unqualified. | Reuse the parser where the wire form matches. Qualify each selector, RAT and delivery mode per firmware. |
| Implementation ownership | Codex owns the common T830 decoder and product integration on `codex/t830-edmfapp-product`. The heritage research report at `32f7f59d4` and the P35 discovery branch are evidence. | MC7510 and ER701 use the common carrier projection. Shared EDMFAPP reports use the same decoder on all four platforms. The ER701 runtime also supplies native MIPC measurements. Device qualification stays with the device owners. |

### Y5-210MU P44 LTE comparison

The three P44 captures are pinned in the heritage comparison (`45b0655fb`, `docs/reference/y5/EDMFAPP-Y5-CROSS-PLATFORM-20261210.md`). The paired round returned five LTE DL carriers and one UL carrier, 20 labelled RX paths, five measurement rows, and BLER lists with counts five and one. LTE serving RSRP and SNR followed the P35 encodings. The NR queries returned empty or historical banks during LTE service. The subsequent loaded LTE transfer supplied the independent rate calibration.

P44 returned four LTE neighbour records and reported uplink fields on the B32 secondary despite its absence from the 6,3 UL list. A named secondary row or grant alone cannot establish an uplink on a downlink-only band. The P44 result supports sharing the wire reader while retaining the serving topology, RAT and firmware provenance for each observation.

The subsequent 50 MB LTE transfer (heritage commit `226dba2c8`, capture SHA-256 `a57eaa122de26d554290f33a91bf8a8973685164d509fb3446133a70edf1ca1d`) put the 6,23 DL delta 0.23% above the WAN interface and LTE PDCP 0.29% below it. Integrating 6,11 as bytes/ms recovered 94.3% of the RLC delta across 45 rounds. Peak DL advanced from 8028 to 8249 in the same round that current DL reached 8249. All 45 paired rounds matched the sum of 6,4 in both directions. Secondary state changed from 1 (configured) at idle to 2 (activated) under load. The B32 metadata claimed uplink capability while its UL rate remained zero. The E5 RG500L can omit the last LTE/NR RSSI in 6,10 and the last RSRQ in 6,9. Its short-row compatibility evidence concerns layout; these transfer measurements qualify Y5 LTE and MC7510 NSA.

### Product decisions

| View | Implemented or deferred | Reason |
|---|---|---|
| Carrier Detail and Signal | Use common decoded signal and named receive paths. Restore valid directional scheduled rates, modulation and MCS to the contract-v3 display. Suppress impossible SDL uplink fields. | Uses fields already in status, preserves unavailable values and shows secondary scheduling without guessing its layer count. |
| Radio Status | Show aggregate DL and UL scheduled rates from complete current carrier samples. Each direction is independent. Keep configured carriers and scheduling evidence separate. A complete current PHY list supersedes released secondaries in the platform cache. Withhold path and measurement groups when reported topology counts change between reads. | An SCC ordinal can be reused. Matching counts and roles alone cannot detect a same-size replacement between reads. |
| Cellular WAN | Retain interface byte totals for usage. Reserve 6,23 for per-RAT radio distribution if a reset-aware interval view is added. | RLC includes radio-layer work. Neither PDCP instance measures NSA WAN volume. |
| Cell Survey | Retain the existing identified survey source. | P44 provided four neighbours, P35 can return an empty list, and the third neighbour measurement remains unqualified. |
| Temporary Status → Cellular pages (owner commission, 10 December) | Performance exposes aggregate directional rates, modem-retained and configuration-scoped observed peaks, interval RLC distribution and secondary grants. Radio Health & Mobility exposes directional raw BLER, incidence counters and observed registration/context changes. | Reset-aware host observation windows; no guessed BLER percentage or carrier attribution. Event delivery and theoretical peak inputs remain unqualified. Report controls remain excluded. |

## Top-level dispatcher and family IDs

The ordinary P35 AT command path is:

1. The MDDB identifies `ATH_CMD_EDMFAPP` as `0x11d` in the command registry. The string `edmfapp` appears in the corresponding ROM name table. `AT_CMD_EDMFAPP = 0x3c` and `__AT_CMD_EDMFAPP__ = 0x38` are from separate enums. These are command IDs, distinct from the AT family's first argument.
2. The ATP text parser at `0x90d8d370` checks set-form syntax and numeric arguments. It builds `atp_mt_dmf_cmd_req_struct`, whose first user argument is the 32-bit `app_id`, and sends `MSG_ID_ATP_MT_DMF_CMD_REQ` (`0xcb1b`). The code at `0x9046cb56` registers that message to `0x9046ca36`.
3. The application dispatcher at `0x9046ca36` routes `5` to `0x9046e4dc` and `6` to `0x9047623a`. Its extension callback `0x90374372` implements family `20001`. The next callback `0x9037210a` returns zero in this build.
4. The response marshaler around `0x90d8688c` switches on confirmation type. The unsolicited result code (URC) marshaler at `0x90d843dc` switches on indication type. Both can produce `+EDMFAPP:` lines. Their type IDs are separate namespaces from request selectors.

The ordinary parser handles set form. The captured test form `AT+EDMFAPP=?` returned `+CME ERROR: 50`. There is no contiguous valid first-argument range on the reconstructed P35 path. `5`, `6` and `20001` reach real application handlers. `20000` passes a separate ATP parsing branch but has no implemented application route in this image. `10000` is intercepted in ATP without dispatching a DMF request. A separate firmware path emits a `10000` indication. Other first arguments, including 0–4, 7, 8 and 9, fall through the reviewed parser and extension routes. This finding covers ordinary P35 ATP, with no conclusion about other firmware, privileged factory interfaces or modem builds.

| First argument | Verified application and request shape | Usability |
|---|---|---|
| **5** | **DMF KPI**. Named P35 traces include `dmf_kpi_at_network_kpi_query_handler`, `DMF_KPI_URC_SWITCH_ENABLE`, `...DISABLE` and `...STATUS_QUERY`. The parser takes `5,<action>,<group>,<mask>`. Actions 0/1/2 disable, enable and query URC switches. Group cases are 1, 2, 3 and 11–15. The mask selects KPI categories spanning attach, bearer, IMS/voice/SMS and NR procedures. The group cases also update internal mode flags before the action check. | Engineering KPI interface. Keep out of production polling. See the group masks and indication inventory below. Delivery on the AP channel remains unqualified. |
| **6** | **DMF APP6, Thin Modem Misc**, the module name from `protocol/dmf/apps/thin_modem_misc/dmf_thin_modem_at_hdlr.c`, `dmf_thin_modem_l5.c`, `dmf_app6_cmd_req_struct` and the `DMF_APP6_*` types. Its formal role is the modem's thin-modem diagnostic and connectivity-statistics application. It handles measurements, carrier details, counters and report controls. The P35 parser takes `6,<cause>[,<param_1>[,<param_2>]]`. | Use the selector table below. An optional parameter at the parser level can still be required by a specific selector. |
| **10000** | Special ATP branch. The input is not forwarded to the application dispatcher. The separate gated emitter at `0x90d1a2a2` formats a three-value URC. The feature is SIM arrears detection. The emitter passes state 1, the procedure discriminator and a cause byte. See the special indication below. | Potential explanation for a registration or attach failure when the operator profile supports the event. |
| **20000** | The extension parser accepts a numeric selector and a string of at most 100 bytes. Neither of the downstream extension handlers claims that ID in P35. | Parser-only branch on the reviewed path. No usable query or setter established. |
| **20001** | Custom KPI branch, identified by its `DMF_CUSTOM_*_CNF` types and KPI counter handlers. Three numeric values follow the family. The first must be 3, the second selects counter group 1 or 2, and the third is a mask. Group 1 checks bits 0–13 and group 2 checks bit 0. The traced handlers emit results and reset or re-baseline KPI state afterwards. The request declaration names the three fields `urc_query,group_id,kpi_id`. | Read-and-clear behaviour makes this unsuitable for polling. |
| **8** | **TX antenna/path reporting** on the Infinix X6855 Android firmware. Its engineering app enables and disables an unsolicited report using report ID 0 and a Boolean switch. The payload distinguishes LTE from NR and carries TX0/TX1 antenna IDs and PCC/SCC transmit frequencies. P35's ordinary ATP parser has no family-8 route. | An event subscription control. The OEM payload has no layer, modulation or allocated-PRB field. [Infinix ASD engineering app configuration](https://www.gitgud.io/rama-firmware-dumps/infinix/Infinix-X6855/-/blob/01ca276f5dafb91f900a7755496f8a4f7eaf6a0a/system_ext/etc/dynamic_em/antenna/ASD_Scenario_Detection_dynamic.xml) |
| **Other first arguments** | No ordinary P35 route recovered. P35 voice and bearer diagnostics are present in family 5. | A response prefix alone leaves the matching request unverified. |

The recovered host SDK provides MIPC APIs and equivalents such as current-cell and handover reports. It does not contain the P35 ATP dispatcher source or an authoritative full `app_id` enum. The names above use the original ROM paths and MDDB symbols where available. A formal enum label for each first-argument value was not recovered.

## Family 6 request dispatch

Forms are shown without the common `AT+EDMFAPP=6,` prefix. LTE, NSA and SA availability below describes the handler or returned RAT groups. A RAT group can be empty while idle or disconnected. Common activity values are 2 WCDMA, 7 LTE, 11 NR, 13 EN-DC and 255 unavailable. A selector that explicitly takes a RAT code generally takes 7 or 11, even in NSA.

| Selector and arguments | P35 handler | P35 behaviour and result | Applicability and polling |
|---|---|---|---|
| **1** | `0x90473f72` | **NR resource block counts**, `DMF_APP6_NR_RB_NUM_CNF` (type 2). Returns PCC UL RB count, PCC DL RB count and a flat two-value-per-SCC RB list. The formatter emits up to 16 list entries. Recorded `6,1,2,16,0,16` is PCC UL 2 / DL 16 RBs plus one SCC pair. The NR writer stores each SCC pair in UL, DL order. The compact list lacks a PCI; binding it across topology changes remains unqualified. | NR in NSA/SA. The handler can return a cached or zero record on LTE. On-demand diagnostic, with no reliable standalone carrier attribution. |
| **2** | `0x90473fea` | **MIMO layer information**, `DMF_APP6_MIMO_INFO_CNF` (type 3). Returns activity, PCC UL layers, PCC DL layers, then flat SCC layer tuples of three words. Each produced tuple starts with its RAT discriminator (7 or 11). The formatter caps the list at 24 words. In the recorded LTE reply the header is `7,1,1` (LTE, one PCC UL layer, one PCC DL layer). It is followed by `(7,1,2),(7,0,1),(7,0,2)`. The final word matched the downlink layer count of each named LTE SCC in the paired capture. For LTE, the middle word comes from the same cached one-bit PUSCH field as the detailed SCC report. See the paired capture below. | LTE, NSA and SA branches. The LTE uplink field is unsuitable as a fallback for missing SCC layers. |
| **3** | `0x90474388` | **CA topology**, `DMF_APP6_CA_INFO_CNF` (type 4). One line with four counted lists in LTE DL, LTE UL, NR DL, NR UL order. DL records are index/state/band/BW/two raw fields/PCI/ARFCN. UL records are index/state/band/BW/PCI/ARFCN. The meanings of the two raw DL fields remain provisional. A separate URC uses the same selector. | LTE, NSA and SA. On demand to identify a configured UL leg. Match RAT and PCI with the DL channel/band and retain the distinct UL channel. |
| **4** | `0x9047477a` | **Detailed current cells and scheduling** (types 5–8). Header activity, LTE CC count, NR CC count. WCDMA, PCC and SCC have separate payload types. | LTE, NSA and SA, plus a WCDMA branch. Existing default for Carrier Detail. See field map below. |
| **5,`rat`** | `0x9047495e` | **Neighbour measurement snapshot** (type 9). Context RAT 2, 7 or 11. Returns a cell count, then six integers per cell. Context 2 can return WCDMA/LTE rows, 7 can return LTE/NR/WCDMA, and 11 can return NR/LTE. Each row carries its own RAT. Both explicit LTE and NR requests returned count zero in the reviewed LTE run. | Passive Cell Survey candidate. Channel and physical identity are followed by raw measurements or padding. Per-field units need a populated capture. |
| **6** | `0x90474bec` | **RX-path RSSI**, `DMF_APP6_RX_RSSI_INFO_CNF` (type 10). Activity followed by signed receive-power values in dBm. The handler uses up to four paths per RAT and can concatenate LTE then NR in EN-DC. Unavailable or out-of-range values use `-255`. Recorded LTE reply `7,-87,-83,-78,-87` is the LTE group. | LTE, NSA and SA, plus WCDMA. Potentially useful for a lightweight antenna comparison. Keep the existing `6,9` for named carrier/path data until distribution and timing are qualified. |
| **7** | — | No P35 query case. Bare form returned `CME ERROR: 100`. The `DMF_APP6_NR_RSRP_INFO_IND` type and the config branch for report 7 belong to an event path. | A related Y5 image registers a literal `6,7` URC. No standalone P35 query or live P35 subscription confirmed. |
| **8,`ota_type`** | — | Documented elsewhere with argument 0 or 1. The P35 MDDB and formatter contain `DMF_APP6_OTA_MSG_CNF` (type 14). The P35 APP6 request dispatcher has no case for 8. | No usable retrieval through ordinary P35 ATP. See capability section. |
| **9** | `0x90474f9e` | **Receive-path quality** (types 11–13). LTE/NR carrier counts, followed by labelled path rows. The stock P35 host binary also contains `6,9,1,0` and `6,9,0,1`. Bare P35 command returns current groups and the reviewed P35 snapshot handler reads no optional parameters. | LTE, NSA and SA. Keep existing telemetry. OEM transports can deliver rows separately from the terminal result. |
| **10** | `0x9047549a` | **Carrier-level measurements** (types 15–17). LTE/NR carrier counts and RAT-specific labelled rows. | LTE, NSA and SA. Keep existing telemetry. Matching MDDB names below refine the existing decoder's inferred fields. |
| **11,`rat`** | `0x9047556c` | **Scheduled throughput** (type 18). RAT 7 or 11. Four 32-bit fields in DL current, DL peak, UL current, UL peak order. The LTE branch explicitly loads all four from the profile cache. The NR branch sums separate arrays for current DL and UL under its state/count guards and reads peaks separately. | Lightweight link overview. Six LTE and three NR paired rounds matched the carrier sums in both directions. The download calibrates the downlink scale. Peaks can fall across a topology change. The internal averaging window and exact automatic reset trigger remain open. |
| **12** | `0x9047565a` | **NR xBLER** (type 28). One line per direction with channel type, CC count, initial BLER list, then BLER list. Group 0 uses NR DL membership, group 1 uses NR UL membership. Up to eight entries per list in the formatter. | NR link reliability. Both directional lines had zero carriers during the LTE capture. Active EN-DC supplied two DL entries and one UL entry. Denominator, scaling and sampling window remain open. |
| **13,`rat`** | `0x90475762` | **PDCP byte counts** (type 19). RAT 7 or 11. TX, RX, TX total, RX total, all 64-bit. LTE totals advanced during the timed capture. Previously accumulated NR totals existed during LTE-only service. | Protocol accounting by RAT. The first pair varies across samples. In the EN-DC transfer, the LTE totals held steady and NR covered only a fraction of interface traffic. Reset boundaries and the first pair’s interval remain open. |
| **14,`rat`** | `0x90475800` | **RACH counts** (type 20). Two 64-bit fields, attempts then failures, for RAT 7 or 11. Both RAT branches returned data in the capture. | Random-access health and before/after incident comparison, with timestamp and counter continuity. |
| **15,`rat`** | `0x90475054` | **Handover counts** (type 21). Attempts and failures for RAT 7 or 11. LTE subtracts stored baselines from two 64-bit sources. NR copies cached counters. | Mobility trend. Use event 21 for individual source/target detail. |
| **16,`rat`** | `0x9047510a` | **RRC statistics** (types 22–23). RAT 7 or 11. Connection requests, connection failures, then LTE-only connection time, radio-link failures, re-establishment following reconfiguration failure, handover failure, other failure, and successful re-establishments. Counters are 64-bit. LTE time is 32-bit, unit unverified. | Distinguish access failures, connected-mode loss and recovery. Preserve reset boundaries. |
| **17** | `0x90475246` | **Secondary cell group counts** (type 24). Three 64-bit counts: changes, failed changes and failures. The LTE-only capture retained seven changes. | Historical NSA stability. A nonzero count does not establish current EN-DC. |
| **18** | `0x90475a56` | **LTE BLER** (type 29). Each line carries direction, CC count and one raw BLER per included carrier. Group 0 uses LTE DL membership, group 1 LTE UL membership. The P35 producer walks five DL slots and three UL slots, compacting eligible entries. | Link reliability by direction. Four DL and two UL entries were returned on a four-DL/two-UL topology. Units, averaging and cross-query carrier attribution still need qualification. |
| **19** | `0x9047587c` | **CSI-RS configuration** (types 25–27). Activity, LTE count, NR count, then a named carrier, valid config count and two values per configuration. The ATP formatter permits two LTE list words and eight NR list words per row. | Reference-signal setup for engineering diagnostics. Four LTE carriers returned identifiable rows with zero configurations. The NR PCC reported two configurations with four zero words. The pair semantics remain open. |
| **20,`mask`** | `0x90475dbc` | **Counter reset / re-baseline**. A mask selects counter families. Bits 0–19 have code. For example, bit 17 clears the 32-byte RLC bank. A terminal confirmation is returned. | Interpret discontinuities in support logs. Changing these counters alters subsequent observations. |
| **21** | — | No P35 request case. **Handover URC**, not a read. | See events below. |
| **22** | `0x90475ffe` | **Per-carrier grant counters** (types 30–31). LTE/NR CC counts, then quoted CC name and the two named counts `num_dci_format_0_1` and `num_dci_format_1_1`. | Verified as a secondary-uplink activity signal on P35. The readings are sampled and can fall between reads. They carry no modulation, layer or allocated-PRB field. |
| **23** | `0x904760d4` | **RLC byte counts** (type 32). Four 64-bit values in LTE DL, LTE UL, NR DL, NR UL order. All four are loaded by the producer and all four were nonzero in the capture. | Radio-layer usage and fault isolation. The timed LTE run advanced both LTE counters while NR counters held steady. Bearer and reset lifetimes remain open. |
| **24** | — | No P35 request case. **Registration URC**, not a read. | See events below. |
| **100,`report,value`** | `0x90476144` | **Report controls**. P35 implements report IDs 3, 7, 12, 18 and 21. The code writes per-profile report flags. Some branches start or stop lower-layer measurements or arm additional notifications. Stock contains the 3 enable/disable pair and the matching META database names the SBP flag `SBP_NEED_ENABLE_EDMFAPP_6_3`. | State-changing. Passive consumption of existing events is the only product candidate in this review. |


The 224 bytes at `0x9047623a–0x90476319` implement a comparison tree. Its default at `0x9047625a` sends a negative terminal confirmation. Only 5, 11, 13, 14, 15, 16, 20 and 100 forward optional arguments to a handler. Only 100 forwards both. The query count excludes 20 and 100. Any other selector reaches the unimplemented/default result in the reviewed P35 APP6 request path. A terminal error alone is additional runtime evidence, not a command census.

### Unsolicited reports

- `6,3` also carries CA topology changes. P35's stock consumer labels this path `l5u_edmfapp_lte_nr_cainfo_changed`. The query remains separate from the SBP and runtime URC controls.
- `6,21` carries handover type, result, then source and target RAT blocks. P35 MDDB defines each block's parameter count, RAT, MCC, MNC, MNC digit count, area code, cell identity, band and ARFCN. The P35 input consumer calls `parse_edmfapp_handover_info` and forwards a handover event. Retain both parameter counts and full-width cell IDs. Eligibility to deliver a URC on a given AP channel is unqualified.
- `6,24,<registration_type>` is **registration information**. MDDB indication type 59 is `DMF_APP6_REGISTRATION_INFO_IND`. Its two fields are `cause` (24) and `registration_type`. The P35 stock consumer at `0x90e1a3c0` parses and forwards the value in internal message `0xd26d`, named `MSG_ID_L5IO_L5UNW_REGISTER_CONFIG_IND`. The host SDK gives initial, mobility update, periodic update and emergency registrations as 1–4 in the corresponding MIPC registration indication. Direct equality on the native event and AP delivery conditions still need a paired observation. The nearby wakeup-reason text belongs to a different function.
- MDDB also names an NR RSRP, NR IBLER and LTE BLER indication. A label in the indication enum establishes the type. Firmware, settings and routing determine whether the AP sees it.

## Procedure reporting in family 5

The request is `5,action,group,mask`. Actions 0 and 1 disable and enable selected KPI reports. Action 2 returns the switch status. Confirmation type 1 prints five values after the family: group ID, enabled KPI mask, its Boolean status, disabled KPI mask and its Boolean status. Configuration terminates with a status confirmation. Individual events arrive separately. Group selection writes normal/enhanced mode flags before the action check, including on a status request. A family-5 status read can therefore disturb another consumer’s report mode.

| Group | Mask bits in the P35 group handler | Procedure and SuperConsole use |
|---|---|---|
| 1, 11 | 0–13 | Basic/enhanced LTE and service procedures. In bit order: LTE attach, default EPS bearer, SRVCC, IMS registration, VoLTE drop, outgoing VoLTE, incoming VoLTE, tracking-area update, outgoing CS fallback, incoming CS fallback, outgoing SMS over SGs, incoming SMS over SGs, outgoing SMS over IMS, incoming SMS over IMS. The first, second and eighth are directly relevant to a data router failing to attach or retain service. |
| 2, 12 | 0–6 shared; additional cases in the common group handler | In bit order 0–6: add SCG, SA initial registration, mobility registration update, PDU session establishment, EPS fallback, NR RRC UE lost, NR RRC re-establishment. The group-12 producers also emit bit 7 for SA signalling residence and bit 8 for IMS call audio/video. The bit-7 status path checks enhanced mode. Basic-group delivery of the extra events is unverified. |
| 3, 13 | 0–2 | In bit order: handover status, redirection status and NR RRC connection setup. Useful for explaining a loss of service or a move between RATs. |
| 14 | 0–4 | LTE scheduling request, LTE RRC setup, VoLTE drop, outgoing call and incoming call. The incoming-call gate reads the flag controlled by bit 4 at `0x9046f2fe`, but its report builder writes mask **8** at `0x9046f278`, the same value as outgoing call. An event decoder must account for this ambiguity. |
| 15 | 0 | NR random-access latency. This is an event carrying Msg1 and Msg4 timing, with substantially more detail than the RACH attempt/failure snapshot. |

The MDDB and ATP formatter agree on indication types 1–24 (basic LTE/NR procedures), 25–48 (the corresponding enhanced procedures), and 49–53 (SA signalling residence, LTE scheduling request, LTE RRC setup, NR random-access latency and IMS audio/video). These numbers select internal payload layouts. On the wire, family 5 uses group, KPI ID, reported event and procedure-specific fields. The field map includes PLMN, tracking/location area, cell ID and RAT where supplied. Enhanced payloads can add RSRP, RSRQ, SINR, system tick and reason fields. The NR random-access payload specifically names reason, access type, subcarrier spacing, Msg1 and Msg4 frame/subframe/slot, and Msg4 system tick. No modem-clock-to-host mapping or AP delivery latency was measured.

## Custom KPI counter reports in family 20001

The parser accepts `20001,3,group,mask`. Each selected bit calls a distinct report builder, then the command finishes. The counter report begins with group ID and KPI ID, followed by procedure-specific 32-bit counters. The third field in the request struct is named `kpi_id` but is tested as a bitmask. Its group-1 builders at `0x90373d9a–0x90374244` submit confirmation types 34 through 47 in the same bit order as family 5 group 1 above. Group 2 bit 0 calls `0x903744ae`, which submits type 48 for SCG additions.

| Counter report | Information beyond a success/failure flag |
|---|---|
| LTE attach and tracking-area update | Requests, successes and separate reject-cause counters. Candidate for explaining repeated access failures. |
| Default EPS bearer, SRVCC and SCG addition | Requests, accepts/successes and rejects/failures. Can distinguish earlier network registration from later bearer or SCG setup. |
| IMS registration | Initial requests, 401 response, subsequent authenticated request and success. Relevant to voice-capable products. |
| VoLTE drop and outgoing/incoming calls | Drop or call setup/outcome counters, including selected SIP response codes on the call reports. |
| CS fallback and SMS over SGs/IMS | Direction-specific request/start, success and failure counts, with distinct incoming CS fallback notification/paging counts. |

The builders have read-and-clear/re-baseline effects. Their best fit is an explicitly owned engineering capture where the counter interval matters. The P35 metadata also defines confirmation 33 (custom attach count), indications 60–61 (attach count/call state) and 62–76 (maximum-count events for the 15 procedures). The two command groups above select confirmations 34–48. Metadata for 33 and the separate indications supplies no additional ordinary input selector or proof of AP delivery. Call-state metadata includes a telephone-number field, which is unnecessary for a radio-health timeline.

## Special indication 10000

The emitter at `0x90d1a2a2` checks feature number `0x35e`. Matching P35 MDDB enum key `8b43b300` gives **SBP_SIM_ARREARAGE** (862), and the matching META description calls it SIM arrearage detection. The emitted format is `+EDMFAPP: 10000,state,pid,cause`. This path emits only state **1**, named `SIM_CARD_IN_ARREARS`. The two byte loads at context offsets `0x1ff4` and `0x1ff5` match `l4c_context_struct.sim_arrearage_pid` and `sim_arrearage_cause`. The adjacent byte at `0x1ff3`, written after reporting, matches `sim_arrearage_reported`.

| PID | P35 enum meaning |
|---|---|
| 0 | Location-area update rejection |
| 1 | 2G/3G attach rejection |
| 2 | 4G attach rejection |
| 3 | Attach via BOSS APN |

The status and PID enum type records reference EDB enum keys `b46b4201` and `98a48a00`. The context layout is struct key `6126296500`. The cause byte should be retained with the PID. A per-procedure cause dictionary and an observed AP event are still missing. Useful wording for a support record would attribute the finding to the modem and operator profile. Billing status would require independent confirmation.

## Snapshot experiments on the MC7510

**Provenance.** These are actual AT replies collected by the parallel MC7510 engineering session on 10 December and inspected here. This research session rechecked the captures against the ROM. It did not originate the device requests. Across batches 1 and 2 all 19 query selectors produced replies, including structurally empty ones. The serving snapshot was LTE with four DL carriers and two configured UL legs. A request that names NR can still read historical NR data in that state.

| Question | Observed result | Interpretation |
|---|---|---|
| Does 6,11 add usable information? | At six paired ticks its LTE current DL/UL fields were 727/49, 184/26, 17/27, 206/24, 456/49 and 1011/31. Each of the **12 values** exactly equals the corresponding sum across the named 6,4 carriers. Peaks stayed 62478/9985. | An aggregate scheduled-throughput snapshot can support a lightweight overview and expose retained peaks. Current values add no independent bearer-throughput measurement. The physical unit and averaging interval were not calibrated by this test. |
| Are PDCP and RLC totals populated? | Across 12.04 s, LTE PDCP RX/TX totals advanced 9,104,436/208,655 bytes. LTE RLC DL/UL advanced 9,140,847/214,558 bytes. NR RLC remained 7,140,149,480/84,508,359. | Direction and 64-bit width matter. Concurrent increases support per-layer trend views. Their difference alone cannot measure loss or retransmissions. |
| Are the first PDCP fields also cumulative? | LTE TX/RX went from 34,449/1,282,101 to 622/8,160, while totals rose. NR returned 0/0 alongside positive totals in the earlier LTE-only capture. | Treat the first pair as sampled values until the accumulation interval is established. A decreasing sample is plausible without a bearer reset. |
| Can BLER directions be identified? | 6,18 returned group 0 with four values (3,10,10,0) and group 1 with two (8,3). 6,12 returned groups 0 and 1 with zero carriers. | The 6,3 builder at `0x90474186` sources its named LTE DL, LTE UL, NR DL and NR UL counts from cache offsets 0x78, 0x21c, 0x3c0 and 0x564. Both BLER builders use these same count banks in DL/UL order. This establishes direction independently of sample cardinality. Display units and windows remain open. |
| Can session failures be distinguished? | LTE RACH was 278 attempts/1 failure, handover was 9/0, and RRC was 268/0/34/0/0/0/0/0. NR RACH was 7/0 despite LTE-only service. SCG was 7/0/0. | The third LTE RRC field is connection time, with unknown unit. Baseline changes can affect accumulated values. These are useful before/after counters for incident diagnosis. |
| Did the neighbour query or CSI-RS query supply positive records? | Both 6,5,7 and 6,5,11 returned count zero and OK. 6,19 enumerated one named LTE PCC and three named SCCs, all with zero valid configurations. | The commands worked. This state supplies neither a scale check for positive neighbour measurements nor a sample of a CSI-RS pair. |
| Do optional RAT arguments always select a RAT? | 6,1,7 and 6,1,11 both returned the same 2,16,0,16 payload as the bare query. 6,2,7 and 6,6,7 also succeeded. | The dispatch tree only forwards extra words for the eight explicitly parameterised handlers. An accepted trailing argument on the others is not a supported filter. |

### Dual-n78 EN-DC and a measured download

Batches 5–7 captured a B20 LTE anchor (PCI 273) with an n78 PCC (PCI 284, ARFCN 641376) and a downlink-only n78 SCC (CC index 8, PCI 584, ARFCN 628032). Topology reported one LTE DL and UL carrier, two NR DL carriers and one NR UL carrier. Only complete replies from batch 6 enter the comparisons. Its later timeouts carried no measurements.

| Paired observations | What SuperConsole can use |
|---|---|
| Across three batch-6 rounds the NR PCC UL/DL RB pairs from both 6,1 and 6,4 were 16/64, 2/16 and 10/16. Compact 6,2 still listed three released LTE SCCs. | Use named topology to establish membership before associating compact tuples with carriers. |
| All eight 6,6 RSSIs matched the named primary-carrier paths in 6,9, LTE first and NR second, including two unavailable LTE paths. | A compact PCC-only read is available. Use 6,9 for SCCs, path names and reference-signal quality. |
| NR 6,12 returned DL count 2 with four zero values and UL count 1 with values 3 and 4 (initial BLER, then BLER). In 6,19 the NR PCC reported two configurations and four zero words. The NR SCC reported zero configurations. | A reported zero measurement and an empty list carry different information. Preserve counts for both views. |
| NR 6,11 current DL/UL equalled the 6,4 carrier sums at 6/28, 6/17 and 3165/38. At the end of batch 9 the NR DL value was 9292, made up of 6944 on the PCC and 2348 on the SCC. | A single aggregate read can drive a scheduling overview during EN-DC. The named rows explain which carrier contributed. |
| SCG counts changed from 7/0/0 on LTE to 8/0/0 in EN-DC while the activity code was 13. The LTE DL peak fell from 62478 to 104 across the change. During the later transfer the NR DL peak rose from 3869 to 9292, the highest observed sample. | Interpret peaks within a period of continuous observation. A transition can break continuity. The modem's automatic reset trigger and averaging interval are still unknown. |

Batch 9 recorded HTTP 200 and 50,000,000 payload bytes in 18.764 s (21.32 Mbit/s). The interface and RLC snapshots span 18.85 s and include other traffic. Trapezoidal integration of 179 timestamped 6,11 samples over 18.79 s gives the following totals, with raw rate interpreted as bytes/ms and both RATs summed where indicated.

| Source | Downlink bytes | Uplink bytes |
|---|---:|---:|
| WAN interface, ccmni1 | 67,417,944 | 650,785 |
| 6,23 RLC, LTE + NR | 63,827,798 | 517,999 |
| Integrated 6,11, LTE + NR (rounded) | 64,932,855 | 956,850 |
| 6,13 NR PDCP totals, delta | 3,128,108 | 470,736 |
| 6,13 LTE PDCP totals, delta | 0 | 0 |

The downlink integral was 1.73% above RLC. By leg, LTE integrated to 563,235 bytes against 540,105 RLC bytes and NR to 64,369,620 against 63,287,693. A kbit/s interpretation gives only 8.12 MB combined. This supports the P35 downlink conversion **raw × 8 / 1000 Mbit/s**. The smaller uplink produced a materially different integral from both counters. A loaded upload would independently qualify uplink accuracy.

For SuperConsole, use interface deltas for WAN usage, 6,23 for per-RAT radio-layer bytes and 6,11 for scheduled rate. NR PDCP RX covered only 4.94% of NR RLC DL in this run. LTE PDCP totals held steady. An earlier 98.56 s EN-DC window also showed unchanged LTE PDCP totals, with 4,022,956 NR PDCP RX bytes against 77,975,454 NR RLC DL bytes. The PDCP counters remain useful for protocol diagnosis. Their bearer coverage in NSA is unknown.

### NR resource block and layer ordering

The P35 NR update path resolves the order of the two words in each 6,1 SCC tuple. The PCC UL and DL stores go to cache offsets 0x2a and 0x2c. For a secondary index i starting at one, `0x9047a8f4` writes the same nine-bit UL allocation as the detailed UL bank at `0x9047a9a4`, to byte offset `0x2e + 4*(i-1)`. The counterpart at `0x9047a924` writes the DL allocation subsequently copied into the detailed DL bank at `0x9047aa44`, two bytes later in the compact pair. The associated NR layer values use the same UL-then-DL order, with one added to the incoming two-bit layer field. This resolves tuple direction in the **producer**. The LTE-only run still returned cached 6,1 values, so a compact value alone does not establish a current NR grant or identify a PCI.

### Neighbour records and radio continuity

The 6,5 handler allocates a zero-filled reply and builds six words per cell. The first word is row RAT; channel, physical cell identifier and raw measurement slots follow. The channel and cell-identity semantics are inferred from widths and related consumers. LTE-context LTE/NR rows fill three measurement slots. WCDMA rows leave the last slot at its initial value. In WCDMA context even the LTE-row builder fills only two measurement slots. ATP confirmation type 9 writes at most 270 list words (45 complete rows); the cap is a formatter bound, not an observed neighbour count. There is no PLMN or full cell-identity field proved in this record. For Cell Survey, retain serving context, row RAT and timestamp, and keep the existing richer survey source where available.

For passive 6,21 attribution the host SDK names handover types 1–7 as 3G→3G, 3G→4G, 4G→3G, 4G→4G, 4G→5G, 5G→4G and 5G→5G, with results 1 success and 2 failure. Its source/target TLVs match the shape of the P35 event. For 6,24 the SDK names the type TLV on `MIPC_NW_REGISTER_CONFIG_IND`; the P35 AT consumer forwards a registration-config indication. These are strong candidate mappings for a session history. A paired AT/MIPC event would verify numeric equivalence. A registration update, redirection, SCG change and completed handover have distinct meanings.

### Counter continuity and report controls

The 6,20 bits affect the following 6,11 and 6,14–23 queries. This mapping comes from matching the reset stores to the producer loads, with no reset issued.

| Mask bits | Counter storage affected |
|---|---|
| 0, 1; 2, 3 | LTE/NR RACH attempts; LTE/NR RACH failures |
| 4, 5; 6, 7 | LTE/NR handover attempts; LTE/NR handover failures. The LTE cases advance baselines; NR clears the respective stored counter. |
| 8, 9; 10, 11; 12, 13 | LTE/NR connection requests; LTE/NR connection failures; LTE/NR radio-link failures. LTE connection failures use a baseline. |
| 14 | SCG failure counter, the third 6,17 value |
| 15, 16 | LTE and NR DL/UL throughput peaks respectively |
| 17 | Four 64-bit RLC byte counters |
| 18, 19 | LTE and NR re-establishment cause/success banks respectively |

The P35 META database identifies the per-report SBP byte/bit positions as 139/3 (CA changes), 156/0 (NR RSRP), 157/7 (NR initial BLER), 193/7 (LTE BLER) and 217/7 (handover). These are schema positions. The active operator-profile values and delivery on the AP connection were not read.

For 6,100, the report IDs are 3 CA changes, 7 NR RSRP, 12 NR initial BLER, 18 LTE BLER and 21 handovers. Use 0/1 as the disable/enable interpretation. ID 7 also invokes lower-layer start/stop routines. Enabling 12 or 18 sets additional per-direction flags. The NR 12 **event** carries initial BLER only, whereas its snapshot carries both initial BLER and BLER. The 7 event carries one signed RSRP value; the 24 registration event has no 6,100 control branch. Stack support, event enablement and delivery to a specific AT client are three separate facts.

## Paired secondary uplink capture on P35

The 10 December 2026 read-only test sampled `6,2`, `6,3`, `6,4` and `6,22` within 10–20 ms per round during a 4 MiB, approximately eight-second upload. It matched three LTE SCCs by their `6,4` role and the `6,3` PCI and EARFCN pairs. The final word in the `6,2` tuples matched the named downlink layer count in all 27 SCC observations. Across all rounds, only one ordering fit the independent changes in downlink layers. This observation covers the tested LTE carrier layout.

The uploading secondary had 210–294 reported uplink grants during the six upload samples. Its `6,2` middle word remained zero, as did the `6,4` UL layer, modulation and RB fields. The downlink-only SCC on B32 showed a persistent `1` in the middle of its positionally matched tuple, with no uplink identity or grants. [3GPP TS 36.101 table 5.5-1](https://etsi.org/deliver/etsi_ts/136100_136199/136101/14.27.00_60/ts_136101v142700p.pdf#page=42)

Static analysis explains why `6,2` does not provide an independent LTE uplink layer reading. The P35 update path extracts the same single bit (bit 5) from the same incoming per-entry word and writes it to both caches. The `6,2` compact LTE SCC cache uses offset `0x50` with two-byte records, with the write at `0x90479262`. The detailed carrier cache uses offset `0x22c` with 52-byte records, with the write at `0x90479296`. The `6,4` SCC formatter at `0x90474596` reads the latter for UL MIMO. A positive value in the compact report alone is insufficient to establish current uplink layers on a matched carrier.

The raw response SHA-256 is `d550ebfead94fa9231b0c3c080e332177dafd347172e203e32699c2bbc9294e6`. The upload receipt SHA-256 is `a1ddcc9ab7abf2b7ecb9827644455d96542faa3b19032a8612570bb85f56f9db`. This was one LTE session. NSA and SA secondary behaviour remains unqualified.

## Current telemetry field definitions

### `6,4` detailed carrier records

Following the quoted role, an SCC inserts `scc_state,ul_config` before the common fields. In wire order after that optional pair:

| Fields | Definition and units |
|---|---|
| Band, PCI, ARFCN | RAT-specific band number, physical cell ID and channel number. |
| DL/UL bandwidth | LTE codes 0–5 correspond to 1.4/3/5/10/15/20 MHz. NR code 11 has been observed as 100 MHz in the paired MC7510 report. Other NR codes remain unqualified. |
| DL/UL MIMO, modulation, RB allocation, MCS | Alternating DL/UL fields in that order. Layers and RBs are counts, MCS is an index. Modulation codes 0–5 map to BPSK, QPSK, 16QAM, 64QAM, 256QAM, 1024QAM. Preserve code 6 and unknown codes. |
| PUCCH power, DL/UL transmission mode, PUSCH power | MDDB names `pucch_tx_pwr,dl_tm,ul_tm,pusch_tx_pwr`. Power is represented as dBm by the deployed product. Treat unusual values according to the exact firmware record and activity state. |
| DL/UL throughput quantity | MDDB names `dl_tput,ul_tput`. Existing UI estimates scheduled PHY rate as raw × 8 ÷ 1000 Mbit/s, based on the observed bytes-per-millisecond behaviour. It is a scheduling estimate. |
| DL/UL BWP bandwidth, DL/UL BWP subcarrier spacing, DL/UL BWP centre frequency, LTE target power, LTE measurement bandwidth | Field names recovered. The BWP enums/scales and final LTE field scales need separate qualification. Preserve the raw values. |

Codes ±255 are unavailable in relevant fields. On an LTE SCC, zero layer/modulation/RB fields can coexist with nonzero UL MCS and scheduled throughput. A zero in context and an unavailable value have distinct semantics. Retain the current r19 rendering behaviour.

### `6,9` named receive paths

P35 MDDB field order after the quoted path label:

- **LTE** — `rx_path_rsrp`, `rx_path_utas_phy_idx`, `rx_path_rssi`, `rx_path_snr`, `rx_path_rsrq`. RSRP/RSSI use dBm. SNR/RSRQ use dB. The path index is an integer identifier.
- **NR** — `rx_path_tas_rsrp`, `rx_path_tas_phy_idx`, `rx_path_rssi`, `rx_path_ssb_snr`, `rx_path_ssb_rsrp`, `rs_type`, `rx_path_trs_snr`, `rx_path_trs_rsrp`, `rx_path_rsrq`. Use dBm for RSRP/RSSI, dB for SNR/RSRQ and retain the raw RS type. The names identify SSB and TRS fields where the earlier source could only hypothesise their roles. ±255 denotes unavailable where used.

### `6,10` carrier measurements

- **LTE** — `path_loss,rank,serv_rsrp,serv_rsrq,serv_snr,serv_rssi,measBW_rssi`. The existing capture-derived decoder uses dB passthrough for path loss, RSRP = raw − 140 dBm, RSRQ = raw ÷ 2 − 19.5 dB, SNR = raw ÷ 2 − 23 dB and dBm passthrough for both RSSIs. The MDDB field named `rank` is separate from the instantaneous scheduled layers in `6,4`. It has no qualified display interpretation yet.
- **NR** — `path_loss,rank,brsrp,serv_rsrp,serv_rsrq,ssb_best_beam_id,ssb_snr_avg,ssb_rsrp_avg,trs_snr_avg,trs_rsrp_avg,serv_snr,serv_rssi,active_bwp_rssi`. These are the P35 field names and positions. The earlier provisional CQI at position 9 is **TRS SNR average**. For NR serving RSRP and RSRQ the paired evidence supports raw − 157 dBm and raw ÷ 2 − 43.5 dB, respectively. In batch 7 the PCC values 51/64 give −106 dBm/−11.5 dB, compared with −106 dBm/−11 dB on RX0 10 ms earlier. The SCC values 42/61 give −115 dBm/−13 dB, also within its named path readings. The distinct SSB and TRS averages and the precise interpretation of rank remain separate questions. Keep the existing product behaviour pending a reviewed common correction.

## `6,8` and CA Whitelist

[CN115185538A, paragraphs 172 and 176–179](https://patents.google.com/patent/CN115185538A/zh) documents two retrieval forms, `6,8,0` and `6,8,1`, and a segmented envelope containing a command discriminator, RAT, total byte count, byte offset, chunk byte count and quoted hexadecimal. RAT values include 7 (LTE) and 11 (5G). The P35 MDDB describes `cause,ota_type,act,total_len,offset,segment_len,segment_raw_data_len,segment_raw_data` in `dmf_app6_ota_msg_cnf_struct`. The P35 marshaler prints cause, OTA type, RAT, total bytes, offset, segment length and quoted data. It caps the raw text copied to 512 bytes per segment. Its two discriminator fields precede RAT. Keep the exact firmware envelope with a capture. The P35 ATP parser admits the family-6 grammar, but the P35 APP6 handler has no selector-8 route. P33's corresponding switch also omits selector 8. There is no verified P33/P35 command output to reassemble, and the meaning of argument 0 versus 1 is unverified.

The earlier P38 engineering record independently decoded transmitted `UE-EUTRA-Capability` from a stock modem trace with the existing pycrate decoder. It extracted usable LTE band combinations and showed that network-requested bands and list limits change what appears in an attach. This proves an offline capability comparison is useful. It does not establish that the P38 AT retrieval command works. LTE and NR capability responses can be filtered by the network enquiry. See [3GPP TS 36.331, reception of UECapabilityEnquiry](https://www.3gpp.org/DynaReport/36331.htm) and [3GPP TS 38.331, UE capability transfer procedure](https://www.etsi.org/deliver/etsi_ts/138300_138399/138331/18.06.00_60/ts_138331v180600p.pdf).

For CA Whitelist, keep three independent sources:

1. **Configured policy** from the active-profile `ECACOMB` readback and existing LTEH/OPOTA state. Keep the qualified policy read/write workflow.
2. **Advertised capability for a specific enquiry** from a decoded trace, or from a future firmware with verified `6,8` retrieval. Preserve the enquiry filter, RAT container, capture time, firmware, operator profile and active policy. Decode LTE base/additional/reduced lists and the NR/NR-MRDC band and feature-set combinations. Preserve repeated bands and distinct DL/UL bandwidth classes.
3. **Observed current aggregation** from `6,3` and `6,4`, including which carriers are configured or currently report activity.

A positively observed advertised combination is useful corroboration for explaining whether the active policy reached the network in that session. An omitted combination carries no reliable rejection signal without the matching enquiry, list limits and policy context. A useful first product surface would be an optional **advertised in this capture** comparison using existing traces. Qualification on a firmware that implements `6,8` should require byte-complete reconstruction, valid offsets and lengths, consistent RAT/log type, and a successful decode against an independent stock capture. Do not trigger a new attach, enable logging, or substitute capability output for the whitelist readback.

## Firmware and source coverage

| Firmware or source | What was actually compared |
|---|---|
| **B05 / V52.P35, ZTE MC7510** | Exact 25 June 2025 ROM and matching EDB/META. Traced parser, application dispatch, request cases, confirmation and URC paths. Prior live captures cover LTE and EN-DC snapshots. December batches 1–9 cover four-carrier LTE, detached NR caches, dual-n78 EN-DC and a measured download. SA behaviour and spontaneous AP event delivery remain open. |
| **V52.P33, ER701 / FG370-EAU lineage** | Compared the corresponding APP6 entry `0x904763ce` and dispatcher at `0x9046cbca` in the exact carved image. Its entire 224-byte APP6 comparison tree is byte-identical at the corresponding address. The extension at `0x90374194` claims 20001 and the next callback at `0x90371f2c` returns zero. It has the same reviewed APP6 selector cases and gaps, including 11/12 and the lack of an 8 request branch. Exact wire units, profile defaults and URC enablement were not qualified. |
| **B04 / V52.P38, ZTE MC7510** | Original ROM hash, P38 MDDB-derived CA structures and earlier hardware/attach evidence are preserved in the engineering records. The archived candidate and both modem slots in the available October factory backup have the P35 ROM hash. The separately downloaded modem image has the P33 hash. The P38 dispatcher bytes and a firmware-identified `6,8` reply were unavailable for this comparison. Do not inherit P35's selector verdicts onto P38. |
| **V181.4.P44, Y5, MD700/T750** | LTE snapshots qualified on Y5 by the paired P44 captures above. The distinct ROM registers literal `6,7`, `6,12`, `6,18` and `6,24` indications. The compared P33/P35 ROMs register `6,3`, `6,21` and `6,24`. A literal-prefix comparison identifies event routing, not a complete query inventory. |
| **Recovered T830 SDK and OEM host consumers** | The SDK names MIPC current-cell/handover fields. The reviewed P35 ZTE `zte_topsw_nwinfo` application contains the two `6,9` command forms. Fibocom's OEM `fibo_send_edmfapp_get_ca_info` and PCC/SCC parsers corroborate `6,4` request/field names across the related host lineage. No host-side source built here was treated as modem implementation. |

## SuperConsole capability assessment

| Candidate product capability | Evidence and use | Qualification still needed |
|---|---|---|
| Connectivity incident summary | 6,14–17 can separate random-access failure, connection failure, radio-link loss, unsuccessful recovery and SCG instability. Read together around an incident. | Timestamp, RAT, continuity and discontinuity handling. Cumulative history can outlive the active RAT. |
| Protocol-layer usage | 6,23 supports per-RAT radio-layer byte trends. 6,13 tracked LTE-only traffic closely but severely under-reported the EN-DC download. Preserve it as a protocol diagnostic. | Reconnect/boot/reset lifetime and PDCP sampling interval. Do not interpret the layer difference as packet loss. |
| Lightweight scheduling overview | 6,11 provides aggregate current and peak DL/UL in one reply. LTE and NR currents reproduced the 6,4 sums. Downlink rate calibrated against RLC and interface deltas. | Loaded uplink accuracy, internal averaging interval and automatic peak reset conditions. |
| Directional link reliability | 6,12 and 6,18 expose DL/UL BLER lists. The NR snapshot also supplies initial BLER. This could explain impaired throughput on an otherwise strong cell. | Scale, denominator, elapsed window and index binding across topology changes. |
| Mobility and registration timeline | Family 5 procedures and the 6,3/21/24 events could distinguish CA change, redirection, handover, initial registration and mobility updates. Family 5 group 15 could expose contention/latency detail. | Which stock indications reach the existing client, event enum pairing, timing and profile gates. Prefer already available events. |
| Connection-failure explanation | Enhanced KPI reports carry cause and serving-cell context. The 10000 event distinguishes the modem’s SIM-arrears detection procedure. Family 20001 provides selected cause histograms with reset effects. | Event availability, operator interpretation, and explicit ownership of any destructive counter read. |
| Passive Cell Survey | 6,5 exposes cached inter-RAT neighbours. A context request can return other RATs. | Positive row and scales; empty results preserve an unknown/empty sample. No complete band survey or operator identity is established. |
| Antenna and reference-signal diagnostics | 6,6 and 6,9 provide path measurements; 6,10 separates serving, SSB and TRS measurements. 6,19 identifies carriers with CSI-RS configurations. The provisional NR CQI label in the current decoder corresponds to TRS SNR average in P35. | CSI-RS pair meaning, SSB/TRS scales and presentation of per-path versus serving values. |
| Carrier Detail | 6,1–4, 6,9–10 and 6,22 give allocation, topology, named paths and grants. Secondary uplink activity is observable even where layer/modulation/RB values are incomplete. | The compact RB/layer tuples have no independent identity key. Retain the constraints from the paired upload. |
| CA policy and advertised capability | P33/P35 lack an ordinary 6,8 retrieval route. The trace-based path remains valuable for comparing observed and advertised combinations. | Mark AT retrieval unavailable on these builds. P38 stays unknown and trace evidence stays scoped to its enquiry. |

The common T830 model can record request implementation, snapshot population for a particular RAT, and AP event delivery independently. For example, 6,5 on P35 is a verified query with an empty LTE sample, 6,8 lacks a request path, and 6,24 has a registration event consumer. These three states have different implications for the provider.

The outstanding live checks are bounded: capture a populated 6,5,7 or 6,5,11 against the existing neighbour source when the modem naturally has entries; qualify uplink rate accuracy during an upload and distinguish BLER scale from its averaging window; and compare an already emitted 6,21 or 6,24 with its MIPC event. The most useful additional P38 evidence is the historically pinned ROM or a firmware-identified AT transcript. No subscription change, counter reset, reattach or RAT change was needed to reach the findings above.

## Reproduction pins

The P35 ROM offsets above use base `0x90000000` after carving `md1rom` from the signed container. The P33 offsets use the same analysis base. Matching P35 definitions and the earlier diagnostic capture are retained by the [r19 evidence record](https://github.com/Dee-UK/superconsole/blob/bdf774e2/devices/mc7510/publications/0.9.0-19.md). The existing tools used were the programme nanoMIPS Ghidra extension, the previous MDDB RocksDB extraction and local read-only inspection of OEM files. The nine captures are from the contemporaneous device session. Direct SSH from this research session was refused by the host sandbox before connecting; ADB also lacked local socket permission.

| Input | SHA-256 or stable locator |
|---|---|
| P35 signed modem partition image | `92901451806e321eddaa11dd69d1e9ae0bcc5c791fed9f6e2034ed5374ceb6b1` |
| P35 carved `md1rom` | `84d8a55ac260abb74f41c34c6294d4738a985a9ce13c5cfd636d65e880b74b05` |
| P35 InfoCustom EDB / META XML.GZ | `55b1ee77eb53de1d7bae8dd1222092a2f571c089bbee08e7656c8c095f8d063b` / `9194aad46e858c58055e794469493b9ef2da5a0765bb913449b997513eb90dd1` |
| P33 carved `md1rom` | `7ca0da8c6aafed9ad9a4e96b42de1956d21558905264d0524014cfc00ea64912` |
| P38 historical ROM pin | `907f29d574cabe4bd620003be7924f56217f848b0e4aa601981fe9e6ae3a2abd`, recorded by `MC7510-ECACOMB-INVESTIGATION.md` in the heritage reference |
| Y5 P44 carved `md1rom` | `a2fbefe9e2508a90517da7d8924721277b8c75d71c397294d34b9a2ce5197090` |
| P35 ZTE `zte_topsw_nwinfo` | `9ec79cc50785b3e1325d5b65f033e7cc3b830ee78c5789b84ff48afccb051bfa` |
| Historical P38 capability decoding | `ATTACH_CAPABILITY_FINDINGS.md` in the existing ECACOMB research archive, with the capture provenance and pycrate UPER object identification |
| Host and product field consumers | `fibocom_odm_at_cmd.c` in the recovered OEM SDK, `carriers.go`, `rxpaths.go` and `measurement.go` in [the existing radio engine](../../product/superconsole/radio/engine/mtkphy) |

The AT capture pins below identify the private local engineering evidence. The transcripts do not carry their own firmware-version line; attribution uses the MC7510 session context, its companion carved P35 ROM and matching P35 metadata. Only derived observations appear here.

| AT capture | SHA-256 |
|---|---|
| batch1 | `7282602548c47e7f0ce2e31fe5fdbb564ecfcc6f0a5d5a8fcfb6f573366b6a47` |
| batch2 | `b1c7c337017c1d3f0796b5696e4fe022234f76823f7e263803c4407ee3ab2e56` |
| batch3 | `1fa6a100e400597346367a3b5ccadbbbc9d3890a5cbd4737d78b20a0fe965cb8` |
| batch4 | `96c231ba87dc14938a297bb1aaaa1b6faa70f83b9b45f598af40a89239254063` |
| batch5-nsa-sweep | `4428a6de9adaa5b71721d2ee00c200d87ccfe3daf600a74018a3cc3942634618` |
| batch6-nsa-paired | `4010fe80fc0f2137e9619a21ef4e18942f151203890bef611cccaf91bfb8e9f4` |
| batch7-nsa-paired-rx | `8bab2cb72f237b2c139466a1a6e5bddb58744c8ddef43c7a8eccc7ebcb636ab2` |
| batch8-nsa-pdcp-anchor | `696150831a6baf994e7d23a2e4ba495ce2113ed6b9178a34cedeb07bb4471e91` |
| batch9-controlled-transfer | `b1d582b7d59e38af07ba2854d764e348a42d0cee1895a32b69db455e1acaab2f` |

Batches 5–9 and the measured transfer are also documented in the heritage research report `docs/reference/mc7510/EDMFAPP-FAMILY-DECODE-20261210.md` at commit `32f7f59d4`.

The P35 EDB `enum` keys `80d19000` and `4b227000` record the confirmation and indication types. Both are independent of the selector values in the APP6 dispatch table. The request struct uses `cause` (selector) and two optional values with independent presence flags.

## Temporary product enhancement implementation — 10 December 2026

This is separate from the completed common decoder refactor and deployed r20 / UIr8
release. The new Status → Cellular Performance and Radio Health & Mobility pages
consume the additive schema1 observation method in the existing v3 radio envelope.
Read plans live in the shared MediaTek provider decoder. T750 reuses its accepted
capability gate, transport lock and native decoder process; the MC adapter uses
its existing read route. T830 uses named reads in the existing owned worker,
remaining integration_pending until the new worker is qualified. No extra daemon,
report subscriptions, reset commands or read-and-clear counters are introduced.

The pages poll only while visible (30seconds, optional) and serialize their two
requests. Missing reports remain unavailable; a valid empty BLER list remains
empty. Each direction's scheduled total requires both RAT reports. RLC values
remain exact decimal strings. Derived intervals need two samples with unchanged
provider, boot, configuration and continuous observation, at most120seconds apart;
a decrease in any RLC direction discards the entire interval. Zero bytes have no
traffic percentage. Host observations are bounded and browser-local.

Configuration-scoped peaks are the highest *observed scheduled rate*, not an
invented theoretical ceiling. The modem-retained peak has a separate label and
unknown reset lifetime. BLER direction is established; scaling and window are not,
so the UI labels raw lists without percentages or named-carrier attribution.
RRC connection time stays raw with unknown units. Positive secondary grant samples
are scheduling evidence, never layer or byte counts. A registration/context change
is labelled as an observed snapshot change, never a verified handover event.

The wider commission remains open for calibrated BLER percentages, independently
qualified uplink accuracy, a theoretical ceiling with sufficient configuration
inputs, and detailed passive event correlation. Temporary views make the presently
usable observations visible without turning those unknowns into product claims.

## Permanent Cellular Network consolidation — owner instruction10December2026

The temporary separate viewpoints are superseded by four permanent tabs on the
existing Cellular Network route: Modem & SIM, Connection, Performance, Health &
Events. Old bookmarks are hidden aliases; no duplicate temporary page is listed.
Modem & SIM avoids RF duplication and exposes identifiers only as masked suffixes.
MC's earlier missing fields came from the adapter returning lock status alone;
the existing stock SIM read provides ICCID and a fixed existing read obtains IMSI.
Main's conservative SIM lock parser remains the gate for those optional reads.

Connection uses live netifd addresses/state/uptime and the provider-owned
get_connection read. Network APN/protocol and configured APN/authentication/protocol
remain separate. Activation remains a job-status endpoint. T750 reuses the existing
cellular observation cache; no additional background polling is introduced.

Performance keeps directional scheduled rates and per-RAT modem-retained peaks,
visual accumulated RLC volumes/distribution and reset-aware interval rates. The
page-observed configuration peak is removed: its dependence on page lifetime and
sampling is not useful enough. Independent RAT peaks are never summed into an
invented simultaneous maximum. Exact byte counters move into technical details.
Health presents accumulated reliability summaries (undefined for zero attempts or
inconsistent counter pairs), RRC/RLF/SCG counts and observed connection changes.
Detailed counters and uncalibrated BLER remain expandable technical/engineering
diagnostics. Historic counters and browser observations are not actual modem events.
Grant activity is on demand in Carrier Detail, without changing its regular poll.
The permanent network page reads only on opening/selecting a tab or Refresh.
No persistent logger, reporting subscription or counter reset is added.
