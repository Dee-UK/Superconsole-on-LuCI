# ADR-0028: Temporary admission of the device-named ER701 PHY reset opt-in

- **Status:** Proposed. It records an exception, so the owner must accept it.
- **Owner:** nsmith1979 / ER701 (`nsmith1979/er701-bringup`, Claude session), under the ER701 completion
  delegation (issue #5, comment 7422389233). Principal reconciliation through the existing PR.
- **Date:** 2026-12-04
- **Scope:** the ER701 board contract only. A single boolean, `mediatek,er701-phy-reset`, on
  `/netsys@15100000/ethernet@15100000/mdio-bus`.

## Evidence

- **Observed:** the stock TP-Link ER701 GPL driver resets the Ethernet PHY on every probe. It
  drives GPIO51 and GPIO53 low, waits 100 ms, drives them high, then waits 500 ms before the
  MDIO scan ([ER701-PHY-RESET-REVIEW.md](../../qualification/kernel/ER701-PHY-RESET-REVIEW.md)).
- **Historical (principal review, 7422389233):** the reviewed integrated.1 source already
  contains `mtk_er701_reset_phys()` in `drivers/net/ethernet/mediatek/mtk_eth_soc.c`
  (`227fd4e7…`). It is opt-in on the MDIO node and limited to MT6990. It validates the
  existing stock GPIO51/53 tuples and reproduces the stock sequence.
- **Historical:** the working heritage-B DT sets the opt-in, and the stock DT already carries
  both GPIO tuples.
- **Unverified:** which of the two lines resets the fitted RTL8221B.
- **Inference:** without a reset, the PHY's state after a cold boot depends on LK. Ethernet is
  the management and recovery path.

## Decision

Adopt the existing opt-in from heritage-B through the resolver's adopt-from-reference
mechanism. No driver code changes, and no GPIO, delay or PHY identity is invented. The
resulting contract is `50c83292…`, resolved from nsmith1979's private captures (observed 20:11).
It differs from the integrated `672016d3…` only by this one property.

**Why not the standard binding now:** upstream `mdio-bus` `reset-gpios` takes one line.
Choosing one would drop a reset that stock performs, without knowing which line matters.
That's a behaviour change, made on a guess, to the recovery-critical interface.

## Exception

A device name in a shared-driver property departs from the intent of mandatory rules 1 and 3.

**Removal criteria:** once the line-to-PHY mapping is verified (heritage notes, board trace
or a qualified trial), replace the opt-in with standard bindings:

- `mdio-bus` `reset-gpios`, `reset-delay-us` and `reset-post-delay-us` for the PHY line;
- a `gpio-hog` or a per-device binding for the other line, if it is needed.

At that point the device-named consumer stops being a dependency. Physical networking
qualification is still required, and this ADR does not waive it.

Principal reconciliation: renumbered to avoid the accepted deployment ADR-0027.
This packet imports the proposal and evidence only; it does not adopt a new board
reset property, change a kernel or qualify a new reset sequence.
