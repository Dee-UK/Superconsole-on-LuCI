"""Workspace lifecycle policy (B-BLD-13): verified release reclamation.

A release workspace is reclaimable only if its job **succeeded**, its release was **archived**, the
NAS release **re-verifies now**, it is **not pinned**, **not already reclaimed** and **not
active**. Native failures use the separate diagnostic
archive in cli.py. They are never candidates for disk-pressure reclamation.
Reclaiming removes only the workspace (worker directory); the job
record, log, manifest, receipts and the verified NAS release are retained.

Concurrency: every reclamation and every pin change holds the job's workspace lock and
re-reads the job record under it. Reclamation before an admission wait runs inside the
scheduler lock, so simultaneous submissions see consistent free space.
"""
import fcntl
import json
import os
import time
from contextlib import contextmanager

ACTIVE = ("queued", "staging", "running")
MARGIN = 1.15          # measured peak storage is padded by 15% before it raises an estimate


@contextmanager
def _lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def workspace_lock(cfg, job_id):
    return _lock(cfg.locks_dir / ("workspace-%s.lock" % job_id))


def eligible(job):
    """(True, '') when policy may reclaim the workspace, else (False, reason)."""
    if job.get("cleaned"):
        return False, "already reclaimed"
    if job["status"] in ACTIVE:
        return False, "active (%s)" % job["status"]
    if job["status"] != "succeeded":
        return False, "%s: evidence-preserving clean only" % job["status"]
    if not job.get("archived"):
        return False, "not archived"
    if job.get("pinned"):
        return False, "pinned: %s" % job["pinned"].get("reason", "")
    if not (job.get("guest_dir") or job.get("mac_dir")):
        return False, "no workspace"
    return True, ""


def pin(store, cfg, job_id, reason, by):
    with workspace_lock(cfg, job_id):
        job = store.load(job_id)
        if job.get("cleaned"):
            raise ValueError("job %s workspace already reclaimed" % job_id)
        job["pinned"] = {"reason": reason, "by": by, "at": time.time()}
        store.save(job)
        return job


def unpin(store, cfg, job_id):
    with workspace_lock(cfg, job_id):
        job = store.load(job_id)
        job.pop("pinned", None)
        store.save(job)
        return job


def reclaim(ctx, job_id, log, why, verify, remove):
    """Reclaim one workspace if policy allows. verify(job) -> bool re-verifies the NAS
    release; remove(job) deletes the workspace. Returns bytes freed (0 if kept)."""
    with workspace_lock(ctx.cfg, job_id):
        job = ctx.store.load(job_id)
        ok, reason = eligible(job)
        if not ok:
            return 0
        if not verify(job):
            log("%s: NAS re-verification failed; workspace kept" % job_id)
            return 0
        remove(job)
        size = int((job.get("result") or {}).get("workspace_bytes") or 0)
        job["cleaned"] = time.time()
        job["reclaimed"] = {"at": job["cleaned"], "why": why, "bytes": size,
                            "release_manifest_sha256": (job.get("archived") or {}).get("manifest_sha256")}
        ctx.store.save(job)
        log("%s: workspace reclaimed (%s, %.1f GB)" % (job_id, why, size / 1e9))
        return size


def reclaim_for_space(ctx, short_gb, log, verify, remove, exclude=()):
    """Reclaim eligible workspaces, oldest first, until short_gb is recovered.
    Called inside the scheduler lock. Returns GB freed."""
    candidates = []
    for j in ctx.store.all():
        if j["id"] in exclude:
            continue
        if eligible(j)[0] and j["runner"] == "native-vm":
            candidates.append(j)
    candidates.sort(key=lambda j: j.get("finished") or 0)
    freed = 0.0
    for j in candidates:
        if freed >= short_gb:
            break
        freed += reclaim(ctx, j["id"], log, "before admission", verify, remove) / 1e9
    return freed


def queue_report(job, reasons, spec_disk_gb, spec_mem_mb, now=None):
    """Structured record of why a queued job waits."""
    now = now or time.time()
    since = (job.get("queue") or {}).get("since") or now
    blocking = sorted({r.split(":", 1)[0].strip() for r in reasons})
    return {"since": since, "waited_s": round(now - since, 1), "blocking": blocking,
            "required": {"disk_gb": spec_disk_gb, "mem_mb": spec_mem_mb}, "reasons": reasons,
            "updated": now}


# ---------------------------------------------------------------- measured peaks

def _measurements_path(cfg):
    return cfg.control / "measurements.json"


def measured_peak_gb(job):
    """Peak storage a finished job needed: the larger of its final workspace size and the
    VM disk growth while it ran (an upper bound if other jobs ran concurrently)."""
    r = job.get("result") or {}
    ws = float(r.get("workspace_bytes") or 0)
    start, peak = r.get("start_guest_disk_used"), r.get("peak_guest_disk_used")
    growth = float(peak - start) if start is not None and peak is not None else 0.0
    return max(ws, growth) / 1e9


def record_peak(cfg, job):
    gb = measured_peak_gb(job)
    if gb <= 0:
        return None
    key = "%s/%s" % (job["target"], job["kind"])
    with _lock(cfg.locks_dir / "measurements.lock"):
        p = _measurements_path(cfg)
        data = json.loads(p.read_text()) if p.exists() else {"schema": 1, "builds": {}}
        rows = data["builds"].setdefault(key, [])
        rows.append({"job": job["id"], "peak_gb": round(gb, 2), "status": job["status"],
                     "concurrent": bool((job.get("admitted") or {}).get("concurrent"))})
        data["builds"][key] = rows[-20:]
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, sort_keys=True))
        os.replace(tmp, p)
    return gb


def disk_estimate(cfg, target, kind, declared_gb):
    """(effective_gb, note). Raises the declared request to the padded measured peak;
    never lowers it (a lower measurement is reported as a recommendation)."""
    p = _measurements_path(cfg)
    if not p.exists():
        return declared_gb, ""
    rows = json.loads(p.read_text())["builds"].get("%s/%s" % (target, kind), [])
    if not rows:
        return declared_gb, ""
    peak = max(r["peak_gb"] for r in rows) * MARGIN
    if peak > declared_gb:
        return round(peak, 1), "measured peak %.1f GB (x%.2f) exceeds declared %.1f GB" % (peak / MARGIN, MARGIN, declared_gb)
    return declared_gb, "measured peak %.1f GB; declared %.1f GB could be lowered to %.1f" % (peak / MARGIN, declared_gb, peak)
