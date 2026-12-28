#!/usr/bin/env python3
"""MediaTek LK boot image signing (board step, private inputs; ADR-0015 decision 5).

Native replacement for the FG370 sign_master flow, whose modules are Python 3.10/2.7
bytecode. LK accepts a boot image that carries the board's certificate chain after the
unsigned image:

    unsigned image | cert1 wrapper (copied unchanged) | cert2 wrapper (512-byte header + DER)

cert2's to-be-signed part holds two image hashes, SHA-256 of the header page and SHA-256
of the rest of the unsigned image; nothing else in it depends on the image. The signer takes
a reference image LK already accepts, proves the private key is the image key by verifying
the reference signature with the key's public half, substitutes the candidate's two hashes
(the lengths are unchanged), signs with RSA-PSS SHA-256 (salt length 32), and verifies the
result. The key never leaves the private input.

    sign-lk-boot.py --reference SIGNED_REF --unsigned CANDIDATE --key IMAGE_prvk.pem --output OUT
"""
import argparse
import hashlib
import json
import struct
import runpy
import subprocess
import tempfile
from pathlib import Path

WRAP_MAGIC = bytes.fromhex("88168858")


def tlv(d, pos):
    tag, size, start = d[pos], d[pos + 1], pos + 2
    if size & 0x80:
        n = size & 0x7f
        size, start = int.from_bytes(d[start:start + n], "big"), start + n
    return tag, pos, start, start + size


_image_layout = runpy.run_path(str(Path(__file__).with_name("android_bootimg_v2.py")))["image_layout"]


def layout(img):
    geometry = _image_layout(img)
    return geometry["unsigned_len"], geometry["page"]


def split_signed(img):
    u, page = layout(img)
    if img[u:u + 4] != WRAP_MAGIC or img[u + 8:u + 13] != b"cert1":
        raise ValueError("cert1 wrapper missing")
    c2 = img.find(b"cert2", u, u + 16384) - 8
    if c2 < u or img[c2:c2 + 4] != WRAP_MAGIC:
        raise ValueError("cert2 wrapper missing")
    n = struct.unpack_from("<I", img, c2 + 4)[0]
    der = img[c2 + 512:c2 + 512 + n]
    tag, _, inner, end = tlv(der, 0)
    if tag != 0x30 or end != len(der):
        raise ValueError("cert2 is not one DER sequence")
    t_tag, t0, _, t1 = tlv(der, inner)
    a_tag, _, _, a1 = tlv(der, t1)
    s_tag, _, s0, s1 = tlv(der, a1)
    if (t_tag, a_tag, s_tag) != (0x30, 0x30, 0x03) or der[s0] != 0 or s1 != end:
        raise ValueError("unexpected cert2 structure")
    return {"unsigned": img[:u], "page": page, "cert1": img[u:c2], "cert2_header": img[c2:c2 + 512],
            "der": der, "tbs": (t0, t1), "sig": (s0 + 1, s1), "end": c2 + 512 + n}


def hashes(unsigned, page):
    return hashlib.sha256(unsigned[:page]).digest(), hashlib.sha256(unsigned[page:]).digest()


def openssl(args, data=None):
    return subprocess.run(["openssl", *args], input=data, capture_output=True, check=True).stdout


def verify(tbs, sig, pub_pem, work):
    (work / "t").write_bytes(tbs)
    (work / "s").write_bytes(sig)
    r = subprocess.run(["openssl", "dgst", "-sha256", "-verify", str(pub_pem), "-sigopt", "rsa_padding_mode:pss",
                        "-sigopt", "rsa_pss_saltlen:32", "-signature", str(work / "s"), str(work / "t")],
                       capture_output=True)
    return r.returncode == 0


def sign(reference, unsigned, key):
    ref = split_signed(reference)
    ru, page = ref["unsigned"], ref["page"]
    cu, cpage = layout(unsigned)
    if cpage != page or cu != len(unsigned):
        raise ValueError("candidate is not a complete unsigned image with the reference page size")
    t0, t1 = ref["tbs"]
    tbs = ref["der"][t0:t1]
    rh, rb = hashes(ru, page)
    if tbs.count(rh) != 1 or tbs.count(rb) != 1:
        raise ValueError("reference cert2 does not hash the reference image exactly once each")
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        pub = work / "pub.pem"
        pub.write_bytes(openssl(["pkey", "-in", str(key), "-pubout"]))
        s0, s1 = ref["sig"]
        if not verify(tbs, ref["der"][s0:s1], pub, work):
            raise ValueError("key is not the image key: the reference signature does not verify")
        ch, cb = hashes(unsigned, page)
        new_tbs = tbs.replace(rh, ch).replace(rb, cb)
        (work / "t").write_bytes(new_tbs)
        sig = openssl(["dgst", "-sha256", "-sign", str(key), "-sigopt", "rsa_padding_mode:pss",
                       "-sigopt", "rsa_pss_saltlen:32", str(work / "t")])
        if len(sig) != s1 - s0:
            raise ValueError("signature length differs from the reference")
        der = ref["der"][:t0] + new_tbs + ref["der"][t1:s0] + sig + ref["der"][s1:]
        signed = unsigned + ref["cert1"] + ref["cert2_header"] + der
        out = split_signed(signed)
        o0, o1 = out["tbs"]
        if not verify(out["der"][o0:o1], out["der"][out["sig"][0]:out["sig"][1]], pub, work):
            raise ValueError("candidate signature does not verify")
    return signed, report(signed, tbs, new_tbs, ref["cert1"])


def signature_span(signed):
    """Absolute byte range of the RSA-PSS signature value inside a signed image."""
    out = split_signed(signed)
    base = out["end"] - len(out["der"])
    return base + out["sig"][0], base + out["sig"][1]


def report(signed, ref_tbs, tbs, cert1):
    """RSA-PSS draws a fresh random salt per signature, so the signature bytes differ on
    every run. Everything else is deterministic: the unsigned image, the to-be-signed
    certificate part (which carries the image hashes), both wrappers and the DER framing.
    signed_contents_sha256 covers the signed image with the signature value zeroed; it is
    the reproducible identity of a signed candidate. signed_sha256 identifies one
    particular signing."""
    s0, s1 = signature_span(signed)
    masked = signed[:s0] + b"\0" * (s1 - s0) + signed[s1:]
    h = lambda b: hashlib.sha256(b).hexdigest()
    return {"reference_tbs_sha256": h(ref_tbs), "candidate_tbs_sha256": h(tbs), "cert1_sha256": h(cert1),
            "unsigned_sha256": h(split_signed(signed)["unsigned"]),
            "signed_contents_sha256": h(masked), "signature_offset": s0, "signature_bytes": s1 - s0,
            "signature_sha256": h(signed[s0:s1]), "signature_scheme": "RSA-PSS SHA-256, salt 32 (randomised)",
            "signed_sha256": h(signed), "signed_bytes": len(signed)}


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--reference", type=Path, required=True)
    a.add_argument("--unsigned", type=Path, required=True)
    a.add_argument("--key", type=Path, required=True)
    a.add_argument("--output", type=Path, required=True)
    x = a.parse_args()
    if x.output.exists():
        raise SystemExit("output exists")
    signed, report = sign(x.reference.read_bytes(), x.unsigned.read_bytes(), x.key)
    x.output.write_bytes(signed)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
