# K7 wireless, crypto and cohort gates

Observed: the E5 effective reference selects native cfg80211/mac80211, MT76 core,
MT76 connac and MT7915E as modules. The E5 Wi-Fi fragment now enforces all five
selections. This is the in-tree driver cohort, not permission to install an
OpenWrt SDK's independently compiled mt76/backports module with a different ABI.

The K2 archive's 52 modules passed the common read-only ELF64 verifier: all 3,091
versioned imports match its exact Module.symvers, vermagic agrees and module
providers/dependencies are present. Eleven negative/positive verifier tests cover
wrong CRC/architecture/release, truncated ELF, duplicate exports/modules, missing
providers/dependencies and empty cohorts. IMP-0006 records the refactor of the
existing Y5 CRC reader. Nothing is loaded or rewritten.

The modules advertise no firmware through ELF `.modinfo`. **This does not mean
there is no firmware dependency.** The actual pinned MT7915 source dynamically
requests WM/WA/ROM-patch firmware according to detected hardware and may request
EEPROM defaults. Firmware packages and own-board calibration require separate
source/profile closure. No generic EEPROM is accepted as a substitute for the
unit's calibration. The verifier explicitly marks its metadata-only firmware
inventory incomplete.

The reference crypto/security selections are retained, not silently certified:
SAFEXCEL and generic crypto are enabled, kernel TLS is disabled (userspace TLS
remains separate), crypto manager self-tests are disabled, and module signatures,
SELinux and audit are not selected. These are inherited configuration observations,
not missing-hardware claims or a production security assessment. APK signature
verification, management-zone isolation, TLS lifecycle and API ACL enforcement
belong to the distribution/product gates. Crypto provider correctness/resource
ownership and runtime self-test policy still require review before qualification.

E5 Wi-Fi calibration, firmware, normal OpenWrt wireless orchestration, channel/
regulatory operation, crypto runtime and product security remain open. Native PPE
is independent and does not block first E5 product assembly.
