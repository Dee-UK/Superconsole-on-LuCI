#!/usr/bin/env python3
"""Deterministic Android boot image (header v2) packer for LK-booted boards (ADR-0015
decision 5). Pure Python, no network, no signing: the board signing step appends the
certificate trailer separately.

Layout (AOSP mkbootimg, header v2): one header page, then kernel, ramdisk, second stage,
recovery DTBO and DTB, each padded to the page size. The id field is SHA-1 over each
payload followed by its 32-bit little-endian size, as mkbootimg computes it.

    pack:   android_bootimg_v2.py pack --kernel K --dtb D --board mt6890 --cmdline C \\
                --base 0x40000000 --kernel-offset 0x80000 --ramdisk-offset 0x1000000 \\
                --second-offset 0xf00000 --tags-offset 0x2f00000 --dtb-offset 0x1f00000 \\
                --os-version 0x20000 --pagesize 2048 --output OUT
    verify: android_bootimg_v2.py reproduce REFERENCE.img   (rebuilds the unsigned prefix
            of a signed reference image from its own payloads and compares byte for byte)
"""
import argparse
import hashlib
import json
import struct
import sys

MAGIC = b"ANDROID!"


def pad(data, page):
    return data + b"\0" * ((-len(data)) % page)


def pack(kernel, dtb, board, cmdline, base, kernel_offset, ramdisk_offset, second_offset,
         tags_offset, dtb_offset, os_version, page, ramdisk=b"", second=b""):
    if len(board) > 15 or len(cmdline) > 512 + 1023:
        raise ValueError("board name or command line too long")
    sha = hashlib.sha1()
    for blob in (kernel, ramdisk, second, b"", dtb):   # recovery DTBO is empty
        sha.update(blob)
        sha.update(struct.pack("<I", len(blob)))
    ident = sha.digest() + b"\0" * 12
    cmd = cmdline.encode()
    hdr = bytearray()
    hdr += MAGIC
    hdr += struct.pack("<10I", len(kernel), base + kernel_offset, len(ramdisk), base + ramdisk_offset,
                       len(second), base + second_offset, base + tags_offset, page, 2, os_version)
    hdr += board.encode().ljust(16, b"\0")
    hdr += cmd[:512].ljust(512, b"\0")
    hdr += ident
    hdr += cmd[512:].ljust(1024, b"\0")
    hdr += struct.pack("<IQI", 0, 0, 1660)              # recovery dtbo size/offset, header size
    hdr += struct.pack("<IQ", len(dtb), base + dtb_offset)
    assert len(hdr) == 1660
    return pad(bytes(hdr), page) + pad(kernel, page) + pad(ramdisk, page) + pad(second, page) + pad(dtb, page)


def image_layout(img):
    """One geometry definition for packing diagnostics and the LK signer."""
    if len(img) < 1660 or img[:8] != MAGIC:
        raise ValueError("not a complete Android v2 header")
    ks, ka, rs, ra, ss, sa, ta, page, ver, osv = struct.unpack_from("<10I", img, 8)
    if ver != 2:
        raise ValueError("header version %d, want 2" % ver)
    if page < 1660 or page & (page - 1):
        raise ValueError("invalid boot page size")
    if struct.unpack_from("<I", img, 1632)[0]:
        raise ValueError("recovery DTBO section is not supported by this packer")
    dts, dta = struct.unpack_from("<IQ", img, 1648)
    al = lambda v: (v + page - 1) // page * page
    k0 = page
    r0 = k0 + al(ks)
    s0 = r0 + al(rs)
    d0 = s0 + al(ss)
    end = d0 + al(dts)
    if end > len(img):
        raise ValueError("truncated boot image payload")
    return {"page": page, "kernel": (k0, ks), "ramdisk": (r0, rs),
            "second": (s0, ss), "dtb": (d0, dts), "unsigned_len": end}


def parse(img, kernel_offset=0x80000):
    geometry = image_layout(img)
    ks, ka, rs, ra, ss, sa, ta, page, ver, osv = struct.unpack_from("<10I", img, 8)
    dts, dta = struct.unpack_from("<IQ", img, 1648)
    k0, r0, s0, d0 = (geometry[name][0] for name in ("kernel", "ramdisk", "second", "dtb"))
    base = ka - kernel_offset
    cmd = img[64:576].split(b"\0", 1)[0] + img[608:1632].split(b"\0", 1)[0]
    return {"kernel": img[k0:k0 + ks], "ramdisk": img[r0:r0 + rs], "second": img[s0:s0 + ss],
            "dtb": img[d0:d0 + dts], "board": img[48:64].split(b"\0", 1)[0].decode(),
            "cmdline": cmd.decode(), "page": page, "os_version": osv, "base": base,
            "offsets": {"kernel": ka - base, "ramdisk": ra - base, "second": sa - base,
                        "tags": ta - base, "dtb": dta - base},
            "unsigned_len": geometry["unsigned_len"]}


def reproduce(ref, kernel_offset=0x80000):
    p = parse(ref, kernel_offset)
    out = pack(p["kernel"], p["dtb"], p["board"], p["cmdline"], p["base"], p["offsets"]["kernel"],
               p["offsets"]["ramdisk"], p["offsets"]["second"], p["offsets"]["tags"], p["offsets"]["dtb"],
               p["os_version"], p["page"], p["ramdisk"], p["second"])
    return out == ref[:p["unsigned_len"]], p, out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = a.add_subparsers(dest="cmd", required=True)
    pk = sub.add_parser("pack")
    for n in ("kernel", "dtb", "output"):
        pk.add_argument("--" + n, required=True)
    identity = pk.add_mutually_exclusive_group(required=True)
    identity.add_argument("--board")
    identity.add_argument("--contract", help="board image.toml with exact LK header values")
    pk.add_argument("--cmdline", default="")
    for n, d in (("base", "0x40000000"), ("kernel-offset", "0x80000"), ("ramdisk-offset", "0x1000000"),
                 ("second-offset", "0xf00000"), ("tags-offset", "0x2f00000"), ("dtb-offset", "0x1f00000"),
                 ("os-version", "0"), ("pagesize", "2048")):
        pk.add_argument("--" + n, default=d)
    rp = sub.add_parser("reproduce")
    rp.add_argument("reference")
    x = a.parse_args()
    if x.cmd == "pack":
        if x.contract:
            import tomllib
            with open(x.contract, "rb") as f:
                header = tomllib.load(f)["boot"]["header"]
            x.board, x.cmdline = header["board"], header["cmdline"]
            x.base, x.pagesize, x.os_version = header["base"], header["page"], header["os_version"]
            for key in ("kernel", "ramdisk", "second", "tags", "dtb"):
                setattr(x, key + "_offset", header["offsets"][key])
        n = lambda v: int(str(v), 0)
        img = pack(open(x.kernel, "rb").read(), open(x.dtb, "rb").read(), x.board, x.cmdline, n(x.base),
                   n(x.kernel_offset), n(x.ramdisk_offset), n(x.second_offset), n(x.tags_offset),
                   n(x.dtb_offset), n(x.os_version), n(x.pagesize))
        open(x.output, "wb").write(img)
        print(json.dumps({"output": x.output, "bytes": len(img), "sha256": hashlib.sha256(img).hexdigest()}))
    else:
        ok, p, out = reproduce(open(x.reference, "rb").read())
        print(json.dumps({"reproduced": ok, "unsigned_bytes": p["unsigned_len"], "board": p["board"],
                          "cmdline": p["cmdline"], "page": p["page"], "os_version": hex(p["os_version"]),
                          "offsets": {k: hex(v) for k, v in p["offsets"].items()},
                          "unsigned_sha256": hashlib.sha256(out).hexdigest()}))
        sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
