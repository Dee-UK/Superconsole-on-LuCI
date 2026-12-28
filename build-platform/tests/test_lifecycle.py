#!/usr/bin/env python3
"""B-BLD-13 workspace lifecycle: eligibility, pins, reclaim-before-admission, queue
reports, measured peaks, and concurrency (parallel reclaim, pin races, simultaneous
admissions under the scheduler lock)."""
import fcntl, json, sys, tempfile, threading, time, types, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scbuild import lifecycle  # noqa: E402


class Store:
    def __init__(self, jobs):
        self.lock = threading.Lock()
        self.jobs = {j["id"]: dict(j) for j in jobs}
    def all(self):
        with self.lock:
            return [dict(j) for j in self.jobs.values()]
    def load(self, i):
        with self.lock:
            return dict(self.jobs[i])
    def save(self, j):
        with self.lock:
            self.jobs[j["id"]] = dict(j)


def job(i, status="succeeded", archived=True, finished=0, gb=10, **kw):
    j = {"id": i, "target": "t", "kind": "k", "runner": "native-vm", "status": status,
         "guest_dir": "/build/jobs/" + i, "finished": finished,
         "result": {"workspace_bytes": int(gb * 1e9)}}
    if archived:
        j["archived"] = {"manifest_sha256": "m" + i}
    j.update(kw)
    return j


def ctx_for(jobs):
    d = Path(tempfile.mkdtemp())
    cfg = types.SimpleNamespace(locks_dir=d / "locks", control=d)
    return types.SimpleNamespace(cfg=cfg, store=Store(jobs))


class Eligibility(unittest.TestCase):
    def test_matrix(self):
        never = [job("a", status="running"), job("b", status="staging"), job("c", status="queued"),
                 job("d", archived=False), job("e", pinned={"reason": "dev"}), job("f", status="failed"),
                 job("g", status="cancelled"), job("h", cleaned=1.0)]
        for j in never:
            self.assertFalse(lifecycle.eligible(j)[0], j["id"])
        self.assertTrue(lifecycle.eligible(job("ok"))[0])

    def test_unverified_release_kept(self):
        c = ctx_for([job("x")])
        removed = []
        n = lifecycle.reclaim(c, "x", lambda m: None, "t", verify=lambda j: False, remove=removed.append)
        self.assertEqual((n, removed), (0, []))
        self.assertNotIn("cleaned", c.store.load("x"))

    def test_records_retained(self):
        c = ctx_for([job("x")])
        lifecycle.reclaim(c, "x", lambda m: None, "after archive", lambda j: True, lambda j: None)
        j = c.store.load("x")
        self.assertTrue(j["cleaned"] and j["archived"] and j["result"] and j["reclaimed"]["release_manifest_sha256"] == "mx")


class ForSpace(unittest.TestCase):
    def test_oldest_first_and_stops(self):
        c = ctx_for([job("new", finished=30), job("old", finished=10), job("mid", finished=20),
                     job("pin", finished=1, pinned={"reason": "dev"}), job("fail", status="failed", finished=0)])
        gone = []
        freed = lifecycle.reclaim_for_space(c, 15, lambda m: None, lambda j: True, lambda j: gone.append(j["id"]))
        self.assertEqual(gone, ["old", "mid"])
        self.assertAlmostEqual(freed, 20.0)

    def test_excludes_the_waiting_job(self):
        c = ctx_for([job("self")])
        self.assertEqual(lifecycle.reclaim_for_space(c, 5, lambda m: None, lambda j: True, lambda j: None,
                                                     exclude={"self"}), 0)


class Concurrency(unittest.TestCase):
    def test_parallel_reclaim_removes_once(self):
        c = ctx_for([job("x")])
        removed = []
        def slow_remove(j):
            time.sleep(0.05)
            removed.append(j["id"])
        ts = [threading.Thread(target=lifecycle.reclaim, args=(c, "x", lambda m: None, "t", lambda j: True, slow_remove))
              for _ in range(8)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(removed, ["x"])

    def test_pin_during_reclaim_wins_or_waits(self):
        # Pin and reclaim contend for the workspace lock; whichever is second sees the
        # other's result, so a pinned workspace is never removed after the pin succeeded.
        for _ in range(20):
            c = ctx_for([job("x")])
            removed, pinned = [], []
            def do_pin():
                try:
                    lifecycle.pin(c.store, c.cfg, "x", "investigation", "test")
                    pinned.append(True)
                except ValueError:
                    pinned.append(False)
            a = threading.Thread(target=do_pin)
            b = threading.Thread(target=lifecycle.reclaim, args=(c, "x", lambda m: None, "t", lambda j: True, removed.append))
            a.start(); b.start(); a.join(); b.join()
            self.assertNotEqual(bool(removed), pinned[0], "pin succeeded and workspace was still removed")

    def test_simultaneous_admissions_under_scheduler_lock(self):
        # Two submissions each need 15 GB; the shared pool has 20 GB reclaimable. Under the
        # scheduler lock the second sees the first's reclamation, so nothing is removed twice
        # and the second reclaims only what remains.
        c = ctx_for([job("a", finished=1), job("b", finished=2)])
        sched = c.cfg.locks_dir / "scheduler.lock"
        sched.parent.mkdir(parents=True, exist_ok=True)
        removed, freed = [], []
        def admit():
            with open(sched, "a") as f:
                fcntl.flock(f, fcntl.LOCK_EX)
                freed.append(lifecycle.reclaim_for_space(c, 15, lambda m: None, lambda j: True,
                                                         lambda j: removed.append(j["id"])))
                fcntl.flock(f, fcntl.LOCK_UN)
        ts = [threading.Thread(target=admit) for _ in range(2)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(sorted(removed), ["a", "b"])
        self.assertEqual(sorted(freed), [0.0, 20.0])


class Reporting(unittest.TestCase):
    def test_queue_report(self):
        j = {"queue": {"since": 100.0}}
        r = lifecycle.queue_report(j, ["guest disk: 18.1 GB free, need 45.0 + 5.0 reserve",
                                       "guest memory: 900 MB usable"], 45.0, 3500, now=400.0)
        self.assertEqual((r["blocking"], r["waited_s"], r["required"]), (["guest disk", "guest memory"], 300.0,
                                                                         {"disk_gb": 45.0, "mem_mb": 3500}))

    def test_measured_peak_raises_never_lowers(self):
        c = ctx_for([])
        j = job("m", gb=10, result={"workspace_bytes": int(10e9), "start_guest_disk_used": int(50e9),
                                    "peak_guest_disk_used": int(90e9)})
        self.assertAlmostEqual(lifecycle.record_peak(c.cfg, j), 40.0)
        eff, note = lifecycle.disk_estimate(c.cfg, "t", "k", 30.0)
        self.assertAlmostEqual(eff, 46.0)
        eff, note = lifecycle.disk_estimate(c.cfg, "t", "k", 60.0)
        self.assertEqual(eff, 60.0)
        self.assertIn("could be lowered", note)


if __name__ == "__main__":
    unittest.main()
