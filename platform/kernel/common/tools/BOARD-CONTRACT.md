# Declarative board-property contract

`prepare-board-dt.py` consumes one exact input SHA-256. Version 1 permits only
explicit property requirements, deletion and assignment on existing nodes.
Version 2 retains those rules and adds the required `create-nodes` list. A new
node record has exactly `node` and `properties`; each property has exactly
`property` and `value-hex`. Creation is limited to a new leaf below a parent
already present in the input. Existing-node replacement, implicit parents,
nested creation, renaming and node deletion are refused. All names and byte
values pass the same strict validation as version 1.

This is the bounded version decision for the Y5 power-binding correction:
retarget the misnamed SGMII1 helper without discarding its existing MSDC hold.
The correction uses a new version-2 contract; existing version-1 files, native
tool archives, receipts and frozen cohorts remain unchanged.

Validation finishes before DTC runs. The output's complete node/property map
must equal the declared result and its reservation entries must remain exact.
Embedded unit identities are refused, including in new nodes. Version-1 receipt
format/semantics stay unchanged; version-2 receipts identify their new leaf nodes
and explicitly include their declared creation in the preservation statement.
Tests exercise real DTC serialization and refusal boundaries.

`check-power-domains.py` separately checks each declared consumer against the
hash-pinned **actual native binding header**, provider type/argument shape and
availability, including ancestor availability. A valid but wrong domain number
is an error. These source/DT checks do not prove physical power sequencing.
