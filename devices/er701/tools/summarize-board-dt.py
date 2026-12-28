#!/usr/bin/env python3
"""Offline ER701 board-graph summary from a DTB (ER701-BOARD-CAPTURE.md, input 2).

Run on the private workstation, never on the unit:

    python3 -I summarize-board-dt.py PRIVATE-DTBS/part-boot_a.dtb0.dtb > board-summary.txt

Prints only the board wiring facts needed for the ER701 DT contract: MMC/SDIO hosts and
their children, PMIF/SPMI and PMIC (MT6361/MT6319) regulators, fixed regulators, GPIO
keys/LEDs, reserved-memory regions, and for each of these the resolved supply, GPIO,
power-domain, clock and pinctrl references, with MediaTek pinmux values decoded to
pin/function. Properties that can carry unit identity (MAC addresses, serials, chosen
bootargs) are never printed. Review the output before sharing it.

Python 3 standard library only.
"""
import re
import struct
import sys
from pathlib import Path

SKIP_PROP = re.compile(r"(?i)(mac-address|serial|imei|bootargs|kaslr|rng-seed|stdout-path)")
INTEREST = re.compile(r"(?i)(mmc|msdc|sdio|pmif|spmi|mt63[0-9][0-9]|regulator|gpio-keys|gpio-leds|pwm-leds|wifi|wlan|rtl|realtek|"
                      r"pwrseq|mdio|ethernet|usb|mtu3|ufs)")


class Node:
    def __init__(self, name, parent):
        self.name, self.parent, self.props, self.children = name, parent, {}, []

    @property
    def path(self):
        if self.parent is None:
            return "/"
        p = self.parent.path
        return (p if p != "/" else "") + "/" + self.name


def parse(dtb):
    magic, total, off_struct, off_strings, _, version, _, _, size_strings, size_struct = struct.unpack_from(">10I", dtb, 0)
    if magic != 0xD00DFEED:
        sys.exit("not a DTB")
    strings = dtb[off_strings:off_strings + size_strings]
    p, end, root, cur = off_struct, off_struct + size_struct, None, None
    while p < end:
        tok = struct.unpack_from(">I", dtb, p)[0]
        p += 4
        if tok == 1:
            n = dtb.index(b"\0", p)
            name = dtb[p:n].decode(errors="replace")
            p = (n + 4) & ~3
            node = Node(name, cur)
            if cur is None:
                root = node
            else:
                cur.children.append(node)
            cur = node
        elif tok == 2:
            cur = cur.parent
        elif tok == 3:
            ln, nameoff = struct.unpack_from(">II", dtb, p)
            p += 8
            pname = strings[nameoff:strings.index(b"\0", nameoff)].decode(errors="replace")
            cur.props[pname] = dtb[p:p + ln]
            p = (p + ln + 3) & ~3
        elif tok == 9:
            break
    return root


def walk(n):
    yield n
    for c in n.children:
        yield from walk(c)


def cells(v):
    return [struct.unpack_from(">I", v, i)[0] for i in range(0, len(v) - len(v) % 4, 4)]


def strs(v):
    parts = v.split(b"\0")[:-1] if v.endswith(b"\0") else None
    if parts and all(x and all(32 <= c < 127 for c in x) for x in parts):
        return [x.decode() for x in parts]
    return None


def u32(n, name, default=None):
    v = n.props.get(name)
    return cells(v)[0] if v and len(v) >= 4 else default


class Tree:
    def __init__(self, root):
        self.root = root
        self.ph = {}
        for n in walk(root):
            h = u32(n, "phandle") or u32(n, "linux,phandle")
            if h:
                self.ph[h] = n

    def label(self, n):
        rn = n.props.get("regulator-name")
        extra = " [%s]" % strs(rn)[0] if rn and strs(rn) else ""
        return n.path + extra

    def ncells(self, n, name, default):
        return u32(n, name, default)

    def fmt_value(self, owner, pname, v):
        s = strs(v)
        if s is not None:
            return " ".join(repr(x) if " " in x else x for x in s)
        if not v:
            return "(true)"
        if pname in ("pinmux",):
            return " ".join("pin%d:func%d" % (c >> 8, c & 0xFF) for c in cells(v))
        if pname.endswith("-supply") or pname in ("power-supply",):
            t = self.ph.get(cells(v)[0])
            return self.label(t) if t else "phandle %#x" % cells(v)[0]
        if pname.endswith("-gpios") or pname.endswith("-gpio") or pname == "gpios":
            return self.phandle_list(v, "#gpio-cells", 2, lambda args: "pin %d flags %#x%s" % (
                args[0], args[-1], " (active-low)" if args[-1] & 1 else "") if args else "")
        if pname == "interrupt-parent":
            t = self.ph.get(cells(v)[0])
            return t.path if t else "phandle %#x" % cells(v)[0]
        if pname in ("power-domains", "clocks", "resets", "interrupts-extended", "iommus", "mediatek,pericfg",
                     "phys", "nvmem-cells", "memory-region", "mmc-pwrseq", "wakeup-source", "mboxes"):
            cellname = {"power-domains": "#power-domain-cells", "clocks": "#clock-cells", "resets": "#reset-cells",
                        "interrupts-extended": "#interrupt-cells", "iommus": "#iommu-cells", "phys": "#phy-cells",
                        "mboxes": "#mbox-cells"}.get(pname)
            return self.phandle_list(v, cellname, 0, lambda args: " ".join(map(str, args)))
        if pname.startswith("pinctrl-") and pname[8:].isdigit():
            return ", ".join(self.ph[h].path if h in self.ph else "phandle %#x" % h for h in cells(v))
        c = cells(v)
        if len(v) % 4 == 0 and c:
            return " ".join("%#x" % x if x > 9 else str(x) for x in c[:24]) + (" …" if len(c) > 24 else "")
        return "<%d bytes>" % len(v)

    def phandle_list(self, v, cellname, default, fmt):
        c, out, i = cells(v), [], 0
        while i < len(c):
            t = self.ph.get(c[i])
            n = self.ncells(t, cellname, default) if (t is not None and cellname) else default
            args = c[i + 1:i + 1 + n]
            out.append("%s%s" % (t.path if t else "phandle %#x" % c[i], (" " + fmt(args)) if args else ""))
            i += 1 + n
        return "; ".join(out)

    def show(self, n, indent=0, pinctrl=True):
        pad = "  " * indent
        print("%s%s" % (pad, n.path))
        for k in sorted(n.props):
            if k in ("phandle", "linux,phandle") or SKIP_PROP.search(k):
                continue
            print("%s  %s = %s" % (pad, k, self.fmt_value(n, k, n.props[k])))
        if pinctrl:
            for k in sorted(n.props):
                if k.startswith("pinctrl-") and k[8:].isdigit():
                    for h in cells(n.props[k]):
                        t = self.ph.get(h)
                        if t:
                            print("%s  pin group %s:" % (pad, t.path))
                            for g in [t] + list(walk(t))[1:]:
                                for pk in ("pinmux", "pins", "bias-pull-up", "bias-pull-down", "bias-disable",
                                           "drive-strength", "input-enable", "output-high", "output-low"):
                                    if pk in g.props:
                                        print("%s    %s %s = %s" % (pad, g.name, pk, self.fmt_value(g, pk, g.props[pk])))


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    t = Tree(parse(Path(sys.argv[1]).read_bytes()))
    r = t.root
    print("# root model:", strs(r.props.get("model", b"-\0")))
    print("# root compatible:", strs(r.props.get("compatible", b"-\0")))
    print("# nodes:", sum(1 for _ in walk(r)), " phandles:", len(t.ph))
    shown = set()

    def section(title, pred, children=False):
        print("\n## " + title)
        for n in walk(r):
            if id(n) in shown or not pred(n):
                continue
            t.show(n)
            shown.add(id(n))
            if children:
                for c in walk(n):
                    if c is not n and id(c) not in shown:
                        t.show(c, 1, pinctrl=False)
                        shown.add(id(c))

    comp = lambda n: " ".join(strs(n.props.get("compatible", b"")) or [])
    section("MMC/SD/SDIO hosts and their children", lambda n: n is not r and re.search(r"(?i)(-mmc\b|msdc|sdio|mmc-pwrseq|sdhci)", comp(n)), children=True)
    section("PMIF/SPMI and PMICs (with regulators)", lambda n: n is not r and re.search(r"(?i)pmif|spmi|mt63[0-9][0-9]", comp(n)) and
            not re.search(r"(?i)regulator$", comp(n)), children=True)
    section("Fixed and other regulators", lambda n: n is not r and "regulator-name" in n.props or re.search(r"(?i)regulator", comp(n)))
    section("Wi-Fi/WLAN, MDIO/Ethernet, USB", lambda n: n is not r and re.search(r"(?i)wifi|wlan|rtl|realtek|mdio|ethernet|mtu3|usb", comp(n) + " " + n.name)
            and n.path.count("/") <= 3)
    section("GPIO keys and LEDs", lambda n: n is not r and re.search(r"(?i)gpio-keys|gpio-leds|pwm-leds", comp(n)), children=True)
    rm = next((c for c in r.children if c.name == "reserved-memory"), None)
    print("\n## reserved-memory")
    if rm:
        for c in rm.children:
            print("  %s  reg=%s%s" % (c.name, t.fmt_value(c, "reg", c.props["reg"]) if "reg" in c.props else "-",
                                     "  no-map" if "no-map" in c.props else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
