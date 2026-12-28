# Y5 native board candidate

B-KRN-01 uses the independently captured, privately catalogued installed DTB
`y5-installed-board-20261127` (`4303168e…`), not an asserted reconstruction of
either missing historical input. The full input and its unit addresses stay private.
`y5-native-board.contract.json` contains hardware bindings and exact property
operations, consumed by the common offline `prepare-board-dt.py` engine.

The candidate removes the three embedded MAC properties, old trial command-line
properties and the Ethernet clock-state diagnostic marker. It retains physical
PHY host mode, MDIO address/reset timing, storage, clocks, memory and all other
properties/reservation entries. The historical board-name Ethernet compatibility
is replaced by its existing common MT6890 binding. Native static MAC enumeration
must be selected in the matching source cohort; no dynamic vendor topology rewrite.

The existing display GPIO102/104 specifiers become native data/clock descriptors.
Segment mapping comes from IMP-0012's reviewed stock patterns; brightness level 5
matches the documented controller setting. Inherited LCD regulators and DSI must
remain disabled before preparation. The reusable line-display/LED driver owns I/O;
text, status meaning, refresh and brightness policy belong to OpenWrt/product.
GPIO LED and button nodes remain native. Fitted controller identity, complete DT
schema validation and physical output still need qualification.

This is a software candidate. Stable Ethernet addresses must be supplied through
the common per-unit DT/NVMEM or native OpenWrt identity contract after its Y5
provisioning source is established. Deleting unit values does not qualify that
runtime provider. Bootstrap, signed board container and firmware assembly remain
separate gates; no kernel-input assembly admission or deployment is claimed.
Frozen E5 Alpha, swconfig and the accepted Y5 services cohort remain unchanged.
