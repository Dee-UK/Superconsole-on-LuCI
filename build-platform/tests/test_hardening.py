"""Negative and integrity tests for the build controller (design 11 BX-1/BX-2/BX-10).

Runs without the VM, the real NAS or devices: a FakeNas executes the controller's NAS
shell scripts locally under a temporary root. The NAS scripts assume GNU/BusyBox tools
(`stat -c`, `sha256sum`), so run on Linux, e.g. inside the scbuild VM:

    python3 -I -m unittest discover -s build-platform/tests -v
"""
import hashlib
import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scbuild import cli, core  # noqa: E402
from scbuild.backends import Nas  # noqa: E402
from scbuild.core import ScbuildError  # noqa: E402

HAVE_GNU = shutil.which("sha256sum") and subprocess.run(["stat", "-c", "%s", "/"], capture_output=True).returncode == 0


class FakeNas(Nas):
    def _ssh(self, *, batch=True):
        return ["sh", "-c"]


class Ctx:
    def __init__(self, home):
        self.cfg = core.Config(home=Path(home), lima_home=Path(home) / "lima")
        self.cfg.nas_root = str(Path(home) / "nas")
        os.makedirs(self.cfg.nas_root)
        self.cfg.ensure_dirs()
        self.nas = FakeNas(self.cfg)
        self.store = core.JobStore(self.cfg)
        self.vm = None


def sha(b):
    return hashlib.sha256(b).hexdigest()


def stream(b):
    """A real file object (put_stream passes it to ssh as stdin, which needs a fileno)."""
    f = tempfile.TemporaryFile()
    f.write(b)
    f.seek(0)
    return f


class CatalogueArguments(unittest.TestCase):
    def test_invalid_format_cannot_open_controller_or_poison_catalogue(self):
        for action in ("add", "register"):
            with self.subTest(action=action), mock.patch.object(cli, "Ctx") as context:
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stopped:
                    cli.main(["cas", action, "--format", "raw"])
                self.assertEqual(stopped.exception.code, 2)
                context.assert_not_called()


class Evidence(unittest.TestCase):
    good = {"exit_code": 0, "build_seconds": 410.5}

    def test_good(self):
        self.assertEqual(core.success_evidence(self.good, {"Image": "ab"}), [])

    def test_false_success_shapes(self):
        cases = [({"exit_code": 1, "build_seconds": 5}, {"a": "b"}, "exit code"),
                 ({"exit_code": 0, "build_seconds": 0}, {"a": "b"}, "build time"),
                 ({"exit_code": 0}, {"a": "b"}, "build time"),
                 (self.good, {}, "artifact"),
                 (None, None, "exit code"),
                 (dict(self.good, verification={"required_pass": False}), {"a": "b"}, "verification")]
        for result, sums, why in cases:
            with self.subTest(why=why):
                self.assertTrue(any(why in r for r in core.success_evidence(result, sums)))


class Authority(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cfg = core.Config(home=Path(self.tmp), lima_home=Path(self.tmp) / "lima")
        self.cfg.ensure_dirs()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_fail_closed_without_record(self):
        with self.assertRaises(ScbuildError):
            core.check_authority(self.cfg, "/repo/a")

    def test_other_repository_refused(self):
        core.controller_file(self.cfg).write_text(json.dumps({"repository_path": "/repo/a"}))
        with self.assertRaises(ScbuildError):
            core.check_authority(self.cfg, "/repo/b")
        self.assertEqual(core.check_authority(self.cfg, "/repo/a")["repository_path"], "/repo/a")

    def test_classification(self):
        for cmd, action in [("build", None), ("archive", None), ("prepare", None), ("clean", None),
                            ("reproduce", None), ("cancel", None), ("_run", None), ("env", "build"),
                            ("cas", "add"), ("cas", "add-tree"), ("cas", "register"), ("device-lock", "acquire"),
                            ("device-lock", "release")]:
            self.assertTrue(core.is_mutating(cmd, action), (cmd, action))
        for cmd, action in [("status", None), ("targets", None), ("jobs", None), ("logs", None),
                            ("verify", None), ("doctor", None), ("env", "show"), ("cas", "list"),
                            ("device-lock", "status")]:
            self.assertFalse(core.is_mutating(cmd, action), (cmd, action))


@unittest.skipUnless(HAVE_GNU, "needs GNU/BusyBox sha256sum and stat -c (run in the scbuild VM)")
class CasPut(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.ctx = Ctx(self.tmp)
        self.data = b"object bytes\n"
        self.rel = "cas/sha256/%s/%s" % (sha(self.data)[:2], sha(self.data))

    def tearDown(self):
        subprocess.run(["chmod", "-R", "u+w", self.tmp])
        shutil.rmtree(self.tmp)

    def obj(self):
        return Path(self.ctx.nas.path(self.rel))

    def leftovers(self):
        return [p for p in Path(self.ctx.cfg.nas_root).rglob("*partial*")]

    def test_put_ok(self):
        got = self.ctx.nas.put_stream(self.rel, stream(self.data), expected_sha256=sha(self.data))
        self.assertEqual(got, sha(self.data))
        self.assertEqual(self.obj().read_bytes(), self.data)
        self.assertEqual(self.leftovers(), [])

    def test_corrupt_transfer_never_published(self):
        with self.assertRaises(ScbuildError):
            self.ctx.nas.put_stream(self.rel, stream(b"corrupted"), expected_sha256=sha(self.data))
        self.assertFalse(self.obj().exists())
        self.assertEqual(self.leftovers(), [])

    def test_existing_object_never_replaced(self):
        self.obj().parent.mkdir(parents=True)
        self.obj().write_bytes(b"different existing content")
        with self.assertRaises(ScbuildError):
            self.ctx.nas.put_stream(self.rel, stream(self.data))
        self.assertEqual(self.obj().read_bytes(), b"different existing content")
        self.assertEqual(self.leftovers(), [])

    def test_ingest_by_hash(self):
        got, size = self.ctx.nas.ingest_stream(stream(self.data))
        self.assertEqual((got, size), (sha(self.data), len(self.data)))
        self.assertEqual(self.obj().read_bytes(), self.data)
        self.assertEqual(self.ctx.nas.ingest_stream(stream(self.data))[0], got)   # idempotent
        self.assertEqual(self.leftovers(), [])

    def test_ingest_never_replaces_differing_object(self):
        self.obj().parent.mkdir(parents=True)
        self.obj().write_bytes(b"corrupted object stored under the right name")
        with self.assertRaises(ScbuildError):
            self.ctx.nas.ingest_stream(stream(self.data))
        self.assertEqual(self.obj().read_bytes(), b"corrupted object stored under the right name")
        self.assertEqual(self.leftovers(), [])

    def test_existing_identical_object_accepted(self):
        self.ctx.nas.put_stream(self.rel, stream(self.data), expected_sha256=sha(self.data))
        self.assertEqual(self.ctx.nas.put_stream(self.rel, stream(self.data), expected_sha256=sha(self.data)),
                         sha(self.data))


@unittest.skipUnless(HAVE_GNU, "needs GNU/BusyBox sha256sum and stat -c (run in the scbuild VM)")
class Archive(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.ctx = Ctx(self.tmp)
        self.mac = Path(self.tmp) / "mac-job"
        art = self.mac / "artifacts"
        art.mkdir(parents=True)
        self.files = {"Image": b"kernel image\n", "Module.symvers": b"symbols\n"}
        for n, b in self.files.items():
            (art / n).write_bytes(b)
        (art / "SHA256SUMS").write_text("".join("%s  %s\n" % (sha(b), n) for n, b in sorted(self.files.items())))

    def tearDown(self):
        subprocess.run(["chmod", "-R", "u+w", self.tmp])
        shutil.rmtree(self.tmp)

    def job(self, **over):
        j = {"id": "e5-250ma-kernel-20261126t000000z-test", "target": "e5-250ma", "kind": "kernel",
             "runner": "mac-qemu", "mac_dir": str(self.mac), "status": "succeeded", "created": 1.0,
             "finished": 2.0, "git": {"commit": "0" * 40, "dirty": False},
             "artifact_sums": {n: sha(b) for n, b in self.files.items()},
             "result": {"exit_code": 0, "build_seconds": 410.5},
             "spec": {"profile_path": "devices/e5-250ma/e5-250ma.toml", "profile_sha256": "p", "recipe_path": "r",
                      "recipe_sha256": "r", "recipe_text": "#!/bin/sh\n", "profile_text": "schema = 1\n",
                      "inputs": [], "env_vars": {}, "binds": [], "hostname": "h"}}
        j.update(over)
        self.ctx.store.create(j)
        return j

    def release(self, j):
        return Path(self.ctx.nas.path(cli.release_rel(j)))

    def test_false_success_refused_before_nas(self):
        for over in ({"result": {"exit_code": 0, "build_seconds": 0}}, {"artifact_sums": {}},
                     {"result": {"exit_code": 2, "build_seconds": 9}}):
            with self.subTest(over=over):
                shutil.rmtree(self.ctx.cfg.jobs_dir)
                self.ctx.cfg.ensure_dirs()
                j = self.job(**over)
                with self.assertRaisesRegex(ScbuildError, "compilation evidence"):
                    cli.archive_job(self.ctx, j, log=lambda *a: None)
                self.assertFalse(self.release(j).parent.exists())

    def test_archive_then_verify(self):
        j = self.job()
        cli.archive_job(self.ctx, j, log=lambda *a: None)
        rel = self.release(j)
        self.assertTrue((rel / "archive-receipt.json").exists())
        self.assertFalse(os.stat(rel).st_mode & stat.S_IWUSR)
        self.assertEqual([p for p in rel.parent.iterdir() if "partial" in p.name], [])
        r = cli.verify_release(self.ctx, j["target"], j["id"])
        self.assertTrue(r["ok"], r)
        with self.assertRaisesRegex(ScbuildError, "already archived"):
            cli.archive_job(self.ctx, self.ctx.store.load(j["id"]), log=lambda *a: None)

    def test_existing_release_never_overwritten(self):
        j = self.job()
        self.release(j).mkdir(parents=True)
        (self.release(j) / "marker").write_text("keep")
        with self.assertRaisesRegex(ScbuildError, "never overwritten"):
            cli.archive_job(self.ctx, j, log=lambda *a: None)
        self.assertEqual((self.release(j) / "marker").read_text(), "keep")

    def test_tampered_artifact_refused(self):
        j = self.job()
        (self.mac / "artifacts" / "Image").write_bytes(b"tampered\n")
        with self.assertRaisesRegex(ScbuildError, "NAS verification failed"):
            cli.archive_job(self.ctx, j, log=lambda *a: None)
        self.assertFalse(self.release(j).exists())

    def test_unlisted_artifact_refused(self):
        j = self.job()
        (self.mac / "artifacts" / "extra.ko").write_bytes(b"unlisted\n")
        with self.assertRaisesRegex(ScbuildError, "NAS verification failed"):
            cli.archive_job(self.ctx, j, log=lambda *a: None)
        self.assertFalse(self.release(j).exists())

    def test_verify_detects_later_tampering_and_extra_files(self):
        j = self.job()
        cli.archive_job(self.ctx, j, log=lambda *a: None)
        rel = self.release(j)
        subprocess.run(["chmod", "-R", "u+w", str(rel)], check=True)
        (rel / "artifacts" / "extra.ko").write_bytes(b"x")
        self.assertFalse(cli.verify_release(self.ctx, j["target"], j["id"])["artifacts_match_receipt"])
        (rel / "artifacts" / "extra.ko").unlink()
        (rel / "artifacts" / "Image").write_bytes(b"tampered\n")
        r = cli.verify_release(self.ctx, j["target"], j["id"])
        self.assertFalse(r["artifact_checks_passed"])
        self.assertFalse(r["ok"])


class ComponentProfiles(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.recipe = core.REPO_ROOT / "build-platform" / "recipes" / "openwrt-fetch.sh"

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self, ident, body):
        d = self.tmp / ident
        d.mkdir()
        f = d / (ident + ".toml")
        f.write_text(body)
        return f

    def base(self, kind="fetch", network="true", authorised="false"):
        return ('schema = 1\n[component]\nid = "c1"\nname = "C"\narch = "aarch64"\n'
                '[deployment]\nauthorised = %s\n[build.%s]\nrunner = "native-vm"\nenv = "e"\n'
                'recipe = "build-platform/recipes/openwrt-fetch.sh"\nnetwork = %s\n' % (authorised, kind, network))

    def test_component_loads_with_network_fetch(self):
        p = core.load_profile(self.write("c1", self.base()))
        self.assertEqual(p.kind, "component")
        self.assertTrue(p.builds["fetch"].network)
        self.assertIn("c1", p.aliases)

    def test_network_refused_outside_fetch(self):
        with self.assertRaisesRegex(ScbuildError, "may not use the network"):
            core.load_profile(self.write("c1", self.base(kind="sdk")))

    def test_component_cannot_authorise_deployment(self):
        with self.assertRaisesRegex(ScbuildError, "authorised must be false"):
            core.load_profile(self.write("c1", self.base(authorised="true")))

    def test_repository_profiles_load(self):
        profiles = core.load_profiles(catalogue=None, environments=None)
        self.assertIn("openwrt-25.12.6", profiles)
        self.assertIn("e5-250ma", profiles)


class Provenance(unittest.TestCase):
    def test_git_state_names_repository_and_controller(self):
        g = cli.git_state()
        self.assertIn("repository", g)
        self.assertEqual(g["repository"]["path"], str(core.REPO_ROOT.resolve()))
        self.assertRegex(g["controller_sha256"], "^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
