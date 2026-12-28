#!/usr/bin/env python3
"""Compose upstream Linux, OpenWrt generic changes and the first MT6890 memory adaptation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

LOCK = Path(__file__).resolve().parents[1] / "source.lock.json"
INVENTORY = LOCK.with_name("generic-inputs.lock.json")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def prepare_memory(donor, destination, rows):
    outputs = []
    changes = {}
    for row in rows:
        name = row["path"]
        data = (donor / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != row["donor_sha256"]:
            raise ValueError(f"{name}: unexpected donor digest")
        signature = f'static int {row["callback"]}(struct platform_device *pdev)'.encode()
        start = data.index(signature)
        end = data.index(b"\n}", start)
        body = data[start:end]
        if body.count(b"return") != 1 or not body.endswith(b"\n\treturn 0;"):
            raise ValueError(f"{name}: unexpected remove callback")
        updated = body.replace(b"static int", b"static void", 1).replace(b"\n\treturn 0;", b"")
        output = data[:start] + updated + data[end:]
        if hashlib.sha256(output).hexdigest() != row["adapted_sha256"]:
            raise ValueError(f"{name}: adapted result differs from persistent94")
        target = destination / name
        changes[name] = {"before_sha256": digest(target) if target.exists() else None,
                         "donor_sha256": row["donor_sha256"],
                         "after_sha256": row["adapted_sha256"]}
        outputs.append((target, output))
    # Validate the entire step before changing the generated source tree.
    for target, output in outputs:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(output)
    return changes


def verify_generic(reference, ow):
    if digest(INVENTORY) != ow["inventory_sha256"]:
        raise ValueError("unexpected generic input inventory digest")
    inventory = json.loads(INVENTORY.read_text())
    if inventory["archive_sha256"] != ow["tree_sha256"]:
        raise ValueError("generic inventory belongs to another OpenWrt archive")
    generic = reference / "target/linux/generic"
    actual = {"scripts/patch-kernel.sh": digest(reference / "scripts/patch-kernel.sh")}
    for name in ow["overlays"] + ow["patch_groups"]:
        directory = generic / name
        if directory.is_symlink():
            raise ValueError(f"unexpected generic input symlink: {directory}")
        if name in inventory["absent_overlays"]:
            if directory.exists():
                raise ValueError(f"unexpected overlay: {name}")
            continue
        if not directory.is_dir():
            raise ValueError(f"missing generic input directory: {name}")
        for path in sorted(directory.rglob("*")):
            if path.is_symlink():
                raise ValueError(f"unexpected generic input symlink: {path}")
            if path.is_file():
                actual[path.relative_to(reference).as_posix()] = digest(path)
    if actual != inventory["files"]:
        raise ValueError("generic inputs differ from the pinned file inventory")
    return inventory


def compose_generic(archive, openwrt_tree, work, lock):
    linux, ow = lock["linux"], lock["openwrt"]
    if digest(archive) != linux["archive_sha256"]:
        raise ValueError("unexpected Linux archive digest")
    if digest(openwrt_tree) != ow["tree_sha256"]:
        raise ValueError("unexpected scbuild OpenWrt source tree digest")
    # Linux source contains filenames that differ only by case.
    probe = work / "case-test"
    probe.touch()
    if (work / "CASE-TEST").exists():
        raise ValueError("source assembly requires a case-sensitive build volume")
    probe.unlink()
    subprocess.run(["tar", "-xf", archive, "-C", work], check=True)
    # scbuild's signed-tag fetch receipt pins the tree bytes. Only two paths are needed.
    subprocess.run(["tar", "-xf", openwrt_tree, "-C", work, "openwrt/target/linux/generic",
                    "openwrt/scripts/patch-kernel.sh"], check=True)
    reference = work / "openwrt"
    verify_generic(reference, ow)
    kernel = work / ("linux-" + linux["release"])
    generic = reference / "target/linux/generic"
    for name in ow["overlays"]:
        overlay = generic / name
        if overlay.is_dir():
            shutil.copytree(overlay, kernel, dirs_exist_ok=True, symlinks=True)
    with (work / "generic-patches.log").open("w") as log:
        for name in ow["patch_groups"]:
            patches = generic / name
            if patches.is_dir():
                subprocess.run(["sh", reference / "scripts/patch-kernel.sh", kernel.name,
                                patches.relative_to(work)],
                               stdout=log, stderr=subprocess.STDOUT, check=True,
                               cwd=work, env=dict(os.environ, LC_ALL="C", PATCH="patch"))
    return kernel


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--donor-files", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path, help="new private directory")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--memory-only", action="store_true")
    mode.add_argument("--linux-archive", type=Path)
    parser.add_argument("--openwrt-tree", type=Path)
    args = parser.parse_args()
    if bool(args.linux_archive) != bool(args.openwrt_tree):
        parser.error("--linux-archive and --openwrt-tree are required together")
    lock = json.loads(LOCK.read_text())
    # Exclusive reservation: another run cannot replace this packet or its receipt.
    args.output.mkdir(mode=0o700)
    work = (args.output / "work").resolve()
    work.mkdir()
    kernel = work / "overlay" if args.memory_only else compose_generic(
        args.linux_archive, args.openwrt_tree, work, lock)
    changes = prepare_memory(args.donor_files, kernel, lock["memory"]["files"])
    receipt = {"stage": "memory-overlay" if args.memory_only else "generic-and-memory",
               "source_tree": str(kernel.relative_to(args.output.resolve())),
               "lock_sha256": digest(LOCK),
               "recipe_sha256": digest(Path(__file__).resolve()),
               "generic_inventory_sha256": None if args.memory_only else digest(INVENTORY),
               "memory_changes": changes,
               "files": {r["path"]: digest(kernel / r["path"]) for r in lock["memory"]["files"]}}
    # Only a completed stage has a receipt. Failed inputs and logs remain private.
    tmp = work / "receipt.tmp"
    tmp.write_text(json.dumps(receipt, indent=2) + "\n")
    tmp.replace(args.output / "receipt.json")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
