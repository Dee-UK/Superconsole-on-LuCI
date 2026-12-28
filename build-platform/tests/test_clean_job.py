#!/usr/bin/env python3
"""B-BLD-13: `clean --job` reclaims a named failed job only when its evidence is on the NAS."""
import argparse, contextlib, hashlib, io, os, subprocess, sys, tempfile, types, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scbuild import cli, core  # noqa: E402


class Store:
    def __init__(self, jobs): self.jobs = {j["id"]: j for j in jobs}
    def all(self): return list(self.jobs.values())
    def load(self, i): return self.jobs[i]
    def save(self, j): self.jobs[j["id"]] = j


def run(jobs, evidence_files, **kw):
    removed = []
    ctx = types.SimpleNamespace(
        cfg=types.SimpleNamespace(locks_dir=Path(tempfile.mkdtemp())),
        profiles={}, store=Store(jobs),
        nas=types.SimpleNamespace(exists=lambda rel: rel in evidence_files),
        vm=types.SimpleNamespace(agent=lambda op, d: removed.append(d)))
    a = argparse.Namespace(target="openwrt-25.12.6", yes=True, include_failed=False, job=None, evidence=None)
    vars(a).update(kw)
    old = core.resolve_target, core.reconcile
    core.resolve_target = lambda profiles, t: types.SimpleNamespace(id=t)
    core.reconcile = lambda store, j: None
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            cli.cmd_clean(ctx, a)
    finally:
        core.resolve_target, core.reconcile = old
    return removed


def job(i, status="failed"):
    return {"id": i, "target": "openwrt-25.12.6", "status": status, "runner": "native-vm", "guest_dir": "/build/jobs/" + i}


EV = "evidence/build-failures/T"
FILES = {f"{EV}/mine-{p}" for p in ("console.log", "controller.tar.zst", "guest.tar.zst")}


class CleanJob(unittest.TestCase):
    def test_named_failed_with_evidence(self):
        self.assertEqual(run([job("mine"), job("codex")], FILES, include_failed=True, job=["mine"], evidence=EV),
                         ["/build/jobs/mine"])

    def test_named_failed_without_evidence_kept(self):
        self.assertEqual(run([job("mine")], set(), include_failed=True, job=["mine"], evidence=EV), [])

    def test_job_requires_evidence_flag(self):
        self.assertEqual(run([job("mine")], FILES, include_failed=True, job=["mine"]), [])

    def test_legacy_sandbox_exit_is_a_failure_only_with_evidence(self):
        old = job("mine", "succeeded")
        old["result"] = {"exit_code": 1, "build_seconds": 0}
        self.assertEqual(run([old], set(), include_failed=True, job=["mine"], evidence=EV), [])
        self.assertEqual(run([old], FILES, include_failed=True, job=["mine"], evidence=EV),
                         ["/build/jobs/mine"])
        self.assertEqual(old["status"], "succeeded")
        self.assertFalse(cli.failed_workspace(dict(old, archived={"ok": True})))
        self.assertFalse(cli.failed_workspace(dict(old, artifact_sums={"Image": "present"})))

    def test_early_guest_exit_clears_running_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "jobs/mine"
            path.mkdir(parents=True)
            (path / "job.json").write_text('{"env":"missing","env_sha256":"fixture"}')
            result = subprocess.run([sys.executable, "-I", str(core.GUEST_AGENT), "run", str(path)],
                                    env=dict(os.environ, SCBUILD_GUEST_ROOT=tmp),
                                    capture_output=True, start_new_session=True)
            self.assertEqual(result.returncode, 70, result.stderr)
            self.assertFalse((path / "guest.pgid").exists())

    def test_archive_reclaims_only_after_matching_nas_readback(self):
        j = job("mine")
        saved, removed = {}, []
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "mine").mkdir()
            (root / "mine/job.json").write_text("{}")
            j["log"] = str(root / "console.log")
            Path(j["log"]).write_text("failed")
            def put(rel, src, digest):
                data = src.read()
                self.assertEqual(saved.setdefault(rel, data), data, "NAS objects are immutable")

            def readback(rel):
                return hashlib.sha256(saved[rel]).hexdigest()

            ctx = types.SimpleNamespace(
                cfg=types.SimpleNamespace(locks_dir=root, jobs_dir=root), store=Store([j]),
                vm=types.SimpleNamespace(sh=lambda cmd, stdout: stdout.write(b"outputs"),
                                         agent=lambda op, d: removed.append(d)),
                nas=types.SimpleNamespace(put_stream=put, sha256=lambda rel:
                                          "wrong" if rel.endswith("console.log") else readback(rel)))
            for state in ({"pinned": {"reason": "active"}}, {"status": "running"}):
                ctx.store = Store([dict(j, **state)])
                cli.archive_failed_workspace(ctx, "mine", print)
            self.assertFalse(saved)
            ctx.store = Store([j])
            with self.assertRaises(core.ScbuildError):
                cli.archive_failed_workspace(ctx, "mine", print)
            self.assertFalse(removed)
            with Path(j["log"]).open("a") as f:
                f.write("\ndiagnostic archive deferred, workspace retained")
            ctx.nas.sha256 = readback
            cli.archive_failed_workspace(ctx, "mine", lambda msg: None)
            self.assertEqual(len(saved), 3)
            self.assertIn(b"failed", saved.values())
            self.assertFalse((root / "mine/failed-console.log").exists())
            self.assertEqual(removed, [j["guest_dir"]])
            self.assertEqual(j["status"], "failed")

    def test_failed_needs_include_failed(self):
        self.assertEqual(run([job("mine")], FILES, job=["mine"], evidence=EV), [])


if __name__ == "__main__":
    unittest.main()
