# LK root handoff contract v1

`check-lk-root-handoff.py` checks a source-derived **input** requirement offline.
It cannot admit firmware, prove a matching installed LK binary, verify signatures,
change a slot, write storage or demonstrate a successful boot. Those fields are
explicitly false; rejecting a missing root seed must not become a claimed boot test.

Version 1 selects `lk-exact-root-substitution`: an exact DT `root=` seed, declared
slot selectors and boot/root/signature partition labels, devices and byte sizes.
The seed is a bootloader match marker; it is not a partition to mount. Only the
explicit legacy LK boundary uses device numbers. Userspace update/recovery must
discover and verify native labels, not infer layout from numbering. The common
checker has no device-name branch or fixed partition offsets.

The contract requires a read-only filesystem, rootwait, built-in early storage
dependencies and an exact source header hash plus matching macro values. Its
forbidden argument prefixes are declarative. Secondary command lines, ambiguous
roots, stale slot pins, missing/modular early dependencies and mismatching or
duplicate partition mappings are refused. CLI input is a DTB, effective config,
normalized native partition inventory, contract and private pinned LK header.
The receipt binds their hashes. Six regressions include the previously unchecked
loss of the LK root seed. `test_lk_root_handoff.py` runs without vendor source.

The first consumer is the independently prepared Y5 root-board input. Its source
lock distinguishes recovered SDK source from the observed installed/running DTs;
an inference that both use the same algorithm is not exact binary recovery. No
existing cohort or consumer semantics changes. A future admitted firmware contract
requires a separate version decision and real signing, recovery and image gates.
