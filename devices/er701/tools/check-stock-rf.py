#!/usr/bin/env python3
"""Offline ER701 check of requirement 4 (ER701-FACTORY-RECORDS.md): do the stock driver's
live RF settings agree with the redundant factory record?

    python3 -I check-stock-rf.py PRIVATE-FACTORY-COPY-DIR PRIVATE-STOCK-RF-FILE

PRIVATE-FACTORY-COPY-DIR is the directory written by copy-factory-records.sh (wlan_a.img,
wlan_b.img, tp_data.img, optional fs/ with the heritage ER701CAL profile).
PRIVATE-STOCK-RF-FILE is the stock driver's RF readout captured on slot A.

It then runs the common encoder exactly as the product will (calibration/profile.py
encode_verified) and compares the result with the heritage profile. It prints only field
NAMES, yes/no results and hashes of the encoded 128-byte profile: never calibration
values or MAC addresses.
"""
import hashlib
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CMP = runpy.run_path(str(HERE / "compare-wifi-factory.py"))
PROFILE = runpy.run_path(str(HERE.parents[2] / "platform/kernel/common/wireless/rtl8189es/calibration/profile.py"))
FIELDS = PROFILE["FIELDS"]


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    d, rf_path = Path(sys.argv[1]), Path(sys.argv[2])
    recs = {}
    for part in ("wlan_a", "wlan_b"):
        found = CMP["records"]((d / (part + ".img")).read_bytes())
        if len(found) != 1:
            sys.exit("%s: expected exactly one factory record, found %d" % (part, len(found)))
        recs[part] = b"\n".join(found[0][1]) + b"\n"
    macs = sorted(set(CMP["macs"]((d / "tp_data.img").read_bytes())))
    if len(macs) != 1:
        sys.exit("tp_data: expected exactly one MAC, found %d" % len(macs))
    rf = rf_path.read_bytes()
    # A slot-A capture may hold several readouts ("### /proc/<if>/<file>" sections, e.g.
    # wlan0 and its virtual wlan0-vxd, mib_rf and mib_all). They must agree with each other;
    # the encoder then receives the single primary readout (wlan0/mib_rf).
    sections = {}
    cur = None
    for line in rf.decode("ascii", "replace").splitlines():
        if line.startswith("### "):
            cur = line[4:].strip()
            sections[cur] = []
        elif cur is not None:
            sections[cur].append(line)
    if sections:
        def fields(lines):
            out = {}
            for line in lines:
                if ":" in line:
                    k, v = (p.strip() for p in line.split(":", 1))
                    if k in FIELDS:
                        out.setdefault(k, []).append(v)
            return out
        parsed = {n: fields(l) for n, l in sections.items()}
        print("stock readouts: %s" % ", ".join(sorted(parsed)))
        first = next(iter(parsed.values()))
        primary = next((n for n in parsed if n.endswith("/wlan0/mib_rf")), None)
        if primary is None:
            sys.exit("no /proc/wlan0/mib_rf readout in the capture")
        agree = all(v == parsed[primary] for v in parsed.values())
        print("readouts agree with each other: %s" % ("YES" if agree else "NO"))
        for n, v in sorted(parsed.items()):
            diff = [k for k in FIELDS if v.get(k) != parsed[primary].get(k)]
            folded = [k for k in diff if [x.lower() for x in v.get(k, [])] == [x.lower() for x in parsed[primary].get(k, [])]]
            if diff:
                print("  %s differs from %s in: %s%s" % (n, primary, ", ".join(diff),
                      " (letter case only: %s)" % ", ".join(folded) if folded else ""))
        print("encoder input: %s" % primary)
        rf = ("\n".join(sections[primary]) + "\n").encode()
    live = {}
    for line in rf.decode("ascii", "replace").splitlines():
        if ":" in line:
            k, v = (p.strip() for p in line.split(":", 1))
            if k in FIELDS:
                live.setdefault(k, []).append(v)
    factory = recs["wlan_a"].decode().splitlines()
    print("# ER701 stock RF agreement (values withheld)")
    print("redundant factory records identical: %s" % ("YES" if recs["wlan_a"] == recs["wlan_b"] else "NO"))
    for name, value in zip(FIELDS, factory):
        got = live.get(name, [])
        exact = len(got) == 1 and got[0] == value
        folded = len(got) == 1 and got[0].lower() == value.lower()
        print("  %-18s present %d, matches factory: %s" % (name, len(got), "exact" if exact else "case-only" if folded else "NO"))
    try:
        prof = PROFILE["encode_verified"](recs["wlan_a"], recs["wlan_b"], macs[0], rf)
    except ValueError as e:
        print("encode_verified: REFUSED (%s)" % e)
        sys.exit(1)
    h = hashlib.sha256(prof).hexdigest()
    print("encode_verified: OK, profile %d bytes, sha256 %s" % (len(prof), h))
    heritage = [p for p in (d / "fs").rglob("*") if p.is_file() and p.read_bytes()[:8] == b"ER701CAL"] if (d / "fs").exists() else []
    for p in heritage:
        print("heritage profile %s identical to encoded: %s" % (hashlib.sha256(p.read_bytes()).hexdigest()[:12] + "…",
                                                           "YES" if p.read_bytes() == prof else "NO"))


if __name__ == "__main__":
    main()
