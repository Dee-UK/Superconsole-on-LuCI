#!/usr/bin/env python3
"""Offline ER701 boot-image analysis (ER701-BOARD-CAPTURE.md, offline step).

Run on the private workstation copy of a capture, never on the unit:

    python3 -I extract-boot-dtbs.py PRIVATE-DIR/part-boot_a.img [more images] --out PRIVATE-OUT

For each image it reports the full SHA-256, the Android boot header (if present) and
the SHA-256 of the header-declared image length, then finds every flattened device tree
(FDT magic d00dfeed with a sane header), writes it to PRIVATE-OUT and reports its offset,
size, SHA-256 and root model/compatible.

Printed output contains hashes, sizes and DT root strings only, for review before
sharing. The extracted DTBs are private copies of stock firmware: keep them out of Git,
issues and chat.
"""
import argparse
import hashlib
import struct
import sys
from pathlib import Path

FDT_MAGIC = b"\xd0\x0d\xfe\xed"
HIST = {
    "db80a63359b9292c79f58b87f3b3acb2137b5d008c993df7bf0e25c51a57d127": "historical-stock-boot",
    "7263eef8c798833c2083dab1a06f7c78b8ef059b845af7f8f6f44d6ebe7541b2": "historical-DT",
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def tag(h):
    return HIST.get(h, "-")


def android_header(img):
    """Return (version, declared_length) for an Android boot image, else None."""
    if img[:8] != b"ANDROID!":
        return None
    def up(n, p):
        return (n + p - 1) // p * p if p else n
    ver = struct.unpack_from("<I", img, 40)[0]
    if ver >= 3:  # v3/v4: 4096-byte pages, kernel/ramdisk sizes at fixed offsets
        k, r = struct.unpack_from("<II", img, 8)
        total = 4096 + up(k, 4096) + up(r, 4096)
        if ver == 4:
            total += up(struct.unpack_from("<I", img, 1580)[0], 4096)  # boot signature
        return ver, total
    k, _, r, _, s, _, _, page = struct.unpack_from("<IIIIIIII", img, 8)
    total = page + up(k, page) + up(r, page) + up(s, page)
    if ver >= 1:
        total += up(struct.unpack_from("<I", img, 1632)[0], page)  # recovery dtbo
    if ver == 2:
        total += up(struct.unpack_from("<I", img, 1648)[0], page)  # dtb
    return ver, total


def fdt_root(dtb):
    """Return (model, compatible) strings of the root node, best effort."""
    try:
        _, total, off_struct, off_strings, _, _, _, _, _, size_struct = struct.unpack_from(">10I", dtb, 0)
        strings = dtb[off_strings:]
        p, end, depth, props = off_struct, off_struct + size_struct, 0, {}
        while p < end:
            token = struct.unpack_from(">I", dtb, p)[0]
            p += 4
            if token == 1:  # BEGIN_NODE
                n = dtb.index(b"\0", p)
                p = (n + 4) & ~3
                depth += 1
            elif token == 2:  # END_NODE
                depth -= 1
                if depth == 0:
                    break
            elif token == 3:  # PROP
                ln, nameoff = struct.unpack_from(">II", dtb, p)
                p += 8
                if depth == 1:
                    name = strings[nameoff:strings.index(b"\0", nameoff)].decode(errors="replace")
                    if name in ("model", "compatible"):
                        props[name] = " ".join(x.decode(errors="replace") for x in dtb[p:p + ln].split(b"\0") if x)
                p = (p + ln + 3) & ~3
            elif token == 9:
                break
        return props.get("model", "-"), props.get("compatible", "-")
    except (struct.error, ValueError):
        return "?", "?"


def fdts(img):
    i = img.find(FDT_MAGIC)
    while i >= 0:
        if i + 40 <= len(img):
            total, off_struct, off_strings, _, version = struct.unpack_from(">IIIII", img, i + 4)
            if 40 <= total <= len(img) - i and off_struct < total and off_strings < total and 16 <= version <= 17:
                yield i, img[i:i + total]
                i = img.find(FDT_MAGIC, i + total)
                continue
        i = img.find(FDT_MAGIC, i + 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("images", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True, help="private output directory for extracted DTBs")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    print("image\tkind\toffset\tbytes\tsha256\tnote")
    for path in a.images:
        img = path.read_bytes()
        h = sha(img)
        print("%s\tfull\t0\t%d\t%s\t%s" % (path.name, len(img), h, tag(h)))
        hdr = android_header(img)
        if hdr and hdr[1] <= len(img):
            t = sha(img[:hdr[1]])
            print("%s\tandroid-v%d-declared\t0\t%d\t%s\t%s" % (path.name, hdr[0], hdr[1], t, tag(t)))
        elif hdr:
            print("%s\tandroid-v%d-declared\t0\t%d\t-\tdeclared length exceeds image" % (path.name, hdr[0], hdr[1]))
        else:
            print("%s\theader\t0\t8\t-\tmagic %r" % (path.name, img[:8]))
        for n, (off, dtb) in enumerate(fdts(img)):
            d = sha(dtb)
            model, compat = fdt_root(dtb)
            (a.out / ("%s.dtb%d.dtb" % (path.stem, n))).write_bytes(dtb)
            print("%s\tfdt%d\t%d\t%d\t%s\t%s; model=%s; compatible=%s" % (path.name, n, off, len(dtb), d, tag(d), model, compat))
    return 0


if __name__ == "__main__":
    sys.exit(main())
