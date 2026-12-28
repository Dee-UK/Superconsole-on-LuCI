#!/usr/bin/env python3
"""Offline ER701 Wi-Fi factory-record check (ER701-FACTORY-RECORDS.md step 2).

Run on the private workstation against the directory written by copy-factory-records.sh:

    python3 -I compare-wifi-factory.py PRIVATE-FACTORY-COPY-DIR

It extracts the stock-format factory record (seven 28-hex-digit channel arrays followed by
two decimal thermal/crystal scalars) from wlan_a and wlan_b, checks they agree, applies the
same validity rules as the common profile encoder, finds the primary MAC candidates in
tp_data, user-config and the rtw_initmac module parameter and checks they agree, and
decodes any ER701CAL profile left by the heritage build and compares it with the factory
record.

It prints only hashes, offsets, counts, field/key NAMES and yes/no results: never
calibration values or MAC addresses. Review the output before sharing it.
"""
import hashlib
import re
import sys
from pathlib import Path

H28 = re.compile(rb"^[0-9a-fA-F]{28}$")
DEC = re.compile(rb"^[0-9]{1,2}$")
MAC = re.compile(rb"(?<![0-9A-Fa-f:])([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})(?![0-9A-Fa-f:])")
FIELDS = ["pwrlevelCCK_A", "pwrlevelCCK_B", "pwrlevelHT40_1S_A", "pwrlevelHT40_1S_B",
          "pwrdiffHT40_2S", "pwrdiffHT20", "pwrdiffOFDM", "ther", "xcap"]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def short(h):
    return h[:12] + "…"


def lines_with_offsets(raw):
    """Printable runs split on non-printables and newlines, with byte offsets."""
    out, start = [], None
    for i, c in enumerate(raw + b"\0"):
        printable = 32 <= c < 127
        if printable and start is None:
            start = i
        elif not printable and start is not None:
            out.append((start, raw[start:i]))
            start = None
    return out


def records(raw):
    ls = lines_with_offsets(raw)
    found = []
    for i in range(len(ls)):
        block = [l for _, l in ls[i:i + 9]]
        if len(block) == 9 and all(H28.match(x) for x in block[:7]):
            found.append((ls[i][0], block, all(DEC.match(x) for x in block[7:])))
    return found


def validate(block):
    """The common encoder's rules (calibration/profile.py), without the MAC/RF inputs."""
    problems = []
    arrays = [bytes.fromhex(x.decode()) for x in block[:7]]
    if any(v > 63 for a in arrays[:4] for v in a):
        problems.append("power index outside RTL8188E range")
    if any(arrays[4]):
        problems.append("non-zero two-stream difference (unsupported mapping)")
    if any(len(set(a)) != 1 or a[0] >> 4 != a[0] & 15 for a in arrays[5:]):
        problems.append("channel-varying or packed difference (unsupported mapping)")
    if all(DEC.match(x) for x in block[7:]) and any(int(x) > 63 for x in block[7:]):
        problems.append("thermal/crystal outside six-bit range")
    return problems


def macs(raw):
    return [m.group(1).decode().lower() for m in MAC.finditer(raw)]


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    d = Path(sys.argv[1])
    print("# ER701 Wi-Fi factory-record check (values withheld)")
    recs = {}
    for part in ("wlan_a", "wlan_b"):
        p = d / (part + ".img")
        if not p.exists():
            print("%s: missing" % part)
            continue
        raw = p.read_bytes()
        found = records(raw)
        print("%s: image sha256 %s, %d candidate record(s)" % (part, short(sha(raw)), len(found)))
        for off, block, scalars in found:
            text = b"\n".join(block) + b"\n"
            v = validate(block)
            print("  offset %d: record sha256 %s; scalars decimal: %s; encoder rules: %s"
                  % (off, short(sha(text)), "yes" if scalars else "NO", "pass" if not v else "; ".join(v)))
        if found:
            recs[part] = b"\n".join(found[0][1]) + b"\n"
    if "wlan_a" in recs and "wlan_b" in recs:
        print("wlan_a and wlan_b first records identical: %s" % ("YES" if recs["wlan_a"] == recs["wlan_b"] else "NO"))

    cands = {}
    for name in ("tp_data.img", "user-config.img"):
        p = d / name
        if p.exists():
            found = sorted(set(macs(p.read_bytes())))
            cands[name] = found
            print("%s: %d distinct colon-format MAC(s)" % (name, len(found)))
    params = d / "8189es-parameters.txt"
    initmac = None
    if params.exists():
        for line in params.read_text(errors="replace").splitlines():
            if line.startswith("rtw_initmac="):
                v = line.split("=", 1)[1].strip().lower()
                initmac = v if re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", v) else None
        print("rtw_initmac parameter: %s" % ("a MAC" if initmac else "empty/not a MAC"))
    tp = cands.get("tp_data.img", [])
    if len(tp) == 1:
        primary = tp[0]
        print("tp_data single MAC: unicast %s; equals rtw_initmac: %s; present in user-config: %s"
              % ("yes" if not int(primary[:2], 16) & 1 else "NO",
                 ("YES" if primary == initmac else "NO") if initmac else "n/a",
                 "YES" if primary in cands.get("user-config.img", []) else "NO"))
        # No MAC hash is printed: a 48-bit MAC with a known vendor prefix is trivially
        # recoverable from its hash.

    uc = d / "user-config.img"
    if uc.exists():
        raw = uc.read_bytes()
        keys = sorted({m.decode() for m in re.findall(rb"(?<![A-Za-z])(?:[A-Za-z0-9]+_)?(?:xcap|ther|thermal|pwrlevel[A-Za-z0-9_]*|pwrdiff[A-Za-z0-9_]*|wlanMac[A-Za-z0-9_]*)(?![a-z])", raw)})
        print("user-config RF/identity key names: %s" % (", ".join(keys[:40]) or "none"))
        print("user-config contains all nine stock RF field names: %s" % ("yes" if all(f.encode() in raw for f in FIELDS) else "no"))

    fs = d / "fs"
    for f in sorted(fs.glob("*")) if fs.exists() else []:
        if f.name == "PATHS.txt":
            continue
        raw = f.read_bytes()
        note = ""
        if raw[:8] == b"ER701CAL" and len(raw) == 128:
            arrays = raw[24:24 + 98]
            same = None
            if "wlan_a" in recs:
                same = arrays == b"".join(bytes.fromhex(x.decode()) for x in recs["wlan_a"].split(b"\n")[:7])
            prof_mac = ":".join("%02x" % b for b in raw[16:22])
            note = ("ER701CAL v%d profile; arrays equal wlan_a record: %s; thermal/crystal equal: %s; MAC equals tp_data: %s"
                    % (raw[8], "YES" if same else ("NO" if same is not None else "n/a"),
                       ("YES" if "wlan_a" in recs and [raw[22], raw[23]] == [int(x) for x in recs["wlan_a"].split(b"\n")[7:9]] else "NO/n/a"),
                       ("YES" if len(tp) == 1 and prof_mac == tp[0] else "NO/n/a")))
        elif all(f2.encode() in raw for f2 in FIELDS[:7]):
            note = "text with all seven stock array field names"
        print("heritage file %s: %d bytes, sha256 %s %s" % (f.name.split("_")[0] + "/…", len(raw), short(sha(raw)), note))
    return 0


if __name__ == "__main__":
    sys.exit(main())
