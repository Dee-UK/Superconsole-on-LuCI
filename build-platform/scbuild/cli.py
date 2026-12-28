"""scbuild command line: the common SuperConsole build controller."""
import argparse
import fcntl
import importlib.util
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
from contextlib import contextmanager
from pathlib import Path

from . import core, lifecycle
from .backends import Host, Nas, Vm
from .core import ScbuildError

# ------------------------------------------------------------------ helpers


def guest_module():
    spec = importlib.util.spec_from_file_location("scbuild_guest", core.GUEST_AGENT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Ctx:
    def __init__(self, cfg=None):
        self.cfg = cfg or core.Config.load()
        self.cfg.ensure_dirs()
        self.catalogue = core.load_catalogue()
        self.environments = core.load_environments()
        self.profiles = core.load_profiles(catalogue=self.catalogue, environments=self.environments)
        self.store = core.JobStore(self.cfg)
        self.vm = Vm(self.cfg)
        self.nas = Nas(self.cfg)


@contextmanager
def flock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "w")
    fcntl.flock(f, fcntl.LOCK_EX)
    try:
        yield
    finally:
        fcntl.flock(f, fcntl.LOCK_UN)
        f.close()


def human(n):
    if n is None:
        return "-"
    for u in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1000:
            return "%.1f %s" % (n, u)
        n /= 1000.0
    return "%.1f PB" % n


def git_state():
    def g(*a):
        return subprocess.run(["git", "-C", str(core.REPO_ROOT)] + list(a), capture_output=True,
                              text=True).stdout.strip()
    status = g("status", "--porcelain", "--untracked-files=all")
    return {"repository": {"path": str(core.REPO_ROOT.resolve()), "toplevel": g("rev-parse", "--show-toplevel"),
                           "origin": g("remote", "get-url", "origin") or None},
            "commit": g("rev-parse", "HEAD"), "branch": g("rev-parse", "--abbrev-ref", "HEAD"),
            "dirty": bool(status), "status": status.splitlines()[:200],
            "diff_sha256": __import__("hashlib").sha256(g("diff", "HEAD").encode()).hexdigest() if status else None,
            "controller_sha256": core.controller_source_digest()}


def env_rootfs(ctx, env):
    e = ctx.environments[env]
    rid = e.get("rootfs")
    if not rid or rid not in ctx.catalogue:
        raise ScbuildError("environment %s has no published rootfs; run: scbuild env build %s" % (env, env))
    return ctx.catalogue[rid]


# ------------------------------------------------------------------ staging


def stage_to_vm(ctx, entry, log=print):
    has = ctx.vm.agent("cas-has", entry.sha256)
    if has and has["present"]:
        if entry.private:
            ctx.vm.sh("chmod 400 /build/cache/cas/%s/%s" % (entry.sha256[:2], entry.sha256))
        return "cached"
    if not ctx.nas.reachable():
        raise ScbuildError("input %s is not cached in the VM and the NAS is unreachable" % entry.id)
    log("staging %s (%s) from NAS" % (entry.id, human(entry.size)))
    src = ctx.nas.cat_popen(entry.location)
    dst = ctx.vm.popen("python3 /build/manifests/scbuild-guest.py cas-put %s%s" % (entry.sha256, " private" if entry.private else ""),
                       stdin=src.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    src.stdout.close()
    o, e = dst.communicate()
    src.wait()
    if src.returncode != 0 or dst.returncode != 0:
        raise ScbuildError("staging %s failed: %s %s" % (entry.id, src.stderr.read().decode()[-500:],
                                                          e.decode()[-500:]))
    return "staged"


def stage_to_mac(ctx, entry, log=print):
    p = ctx.cfg.home / "cache" / "cas" / entry.sha256[:2] / entry.sha256
    if p.exists() and (p.parent / (entry.sha256 + ".verified")).exists():
        if entry.private:
            p.chmod(0o400)
        return p
    if not ctx.nas.reachable():
        raise ScbuildError("input %s is not cached on the Mac and the NAS is unreachable" % entry.id)
    p.parent.mkdir(parents=True, exist_ok=True)
    log("staging %s (%s) from NAS to Mac cache" % (entry.id, human(entry.size)))
    tmp = p.with_suffix(".partial")
    opener = (lambda path, flags: os.open(path, flags, 0o600)) if entry.private else None
    with open(tmp, "wb", opener=opener) as f:
        r = subprocess.run(ctx.nas._ssh() + ["cat %s" % shlex.quote(ctx.nas.path(entry.location))], stdout=f)
    if r.returncode != 0 or core.sha256_path(tmp) != entry.sha256:
        tmp.unlink(missing_ok=True)
        raise ScbuildError("staging %s to Mac failed or hash mismatch" % entry.id)
    os.chmod(tmp, 0o400 if entry.private else 0o444)
    os.replace(tmp, p)
    (p.parent / (entry.sha256 + ".verified")).write_text(time.strftime("%FT%TZ\n", time.gmtime()))
    return p


def prepare(ctx, profile, kinds=None, log=print):
    ctx.vm.sync_agent()
    done = []
    for kind, spec in sorted(profile.builds.items()):
        if kinds and kind not in kinds:
            continue
        if spec.runner == "native-vm":
            rootfs = env_rootfs(ctx, spec.env)
            done.append((rootfs.id, stage_to_vm(ctx, rootfs, log)))
            r = ctx.vm.agent("env-install", spec.env, rootfs.sha256)
            done.append((spec.env, "installed" if r.get("installed") else "ready"))
            for inp in spec.inputs:
                e = ctx.catalogue[inp["id"]]
                done.append((e.id, stage_to_vm(ctx, e, log)))
        else:
            for inp in spec.inputs:
                e = ctx.catalogue[inp["id"]]
                stage_to_mac(ctx, e, log)
                done.append((e.id, "mac-cache"))
    return done


# ------------------------------------------------------------------ jobs


def snapshot_spec(ctx, profile, spec, source=None):
    recipe = core.REPO_ROOT / spec.recipe
    recipe_text = source.read(spec.recipe) if source else recipe.read_text()
    inputs = []
    for inp in spec.inputs:
        e = ctx.catalogue[inp["id"]]
        d = dict(inp)
        d.update({"sha256": e.sha256, "size": e.size, "unpack": inp.get("unpack", e.format), "private": e.private})
        inputs.append(d)
    snap = {
        "target": spec.target, "kind": spec.kind, "runner": spec.runner, "env": spec.env,
        "inputs": inputs, "binds": spec.binds, "env_vars": spec.env_vars, "hostname": spec.hostname,
        "expect": spec.expect, "artifacts": spec.artifacts, "resources": spec.resources,
        "exclusive": spec.exclusive, "network": spec.network, "recipe_path": spec.recipe,
        "recipe_text": recipe_text, "recipe_sha256": __import__("hashlib").sha256(recipe_text.encode()).hexdigest(),
        "profile_path": str(profile.path.relative_to(core.REPO_ROOT)),
        "profile_sha256": profile.digest, "profile_text": profile.source_text if source else profile.path.read_text(),
    }
    if source:
        snap["source"] = source.identity
    if spec.runner == "native-vm":
        rootfs = env_rootfs(ctx, spec.env)
        snap["env_sha256"] = rootfs.sha256
        snap["env_definition"] = ctx.environments[spec.env]
    bad = core.lint_no_mutable_paths(json.dumps(snap))
    if bad:
        raise ScbuildError("build spec references retired/mutable workspaces: %s" % sorted(set(bad)))
    return snap


def create_job(ctx, snap, origin=None):
    job = {"id": core.new_job_id(snap["target"], snap["kind"]), "target": snap["target"],
           "kind": snap["kind"], "runner": snap["runner"], "status": "queued", "created": time.time(),
           "spec": snap, "git": git_state(), "origin": origin, "exclusive": snap["exclusive"],
           "disk_gb": float(snap["resources"].get("disk_gb", 10)),
           "mem_mb": int(snap["resources"].get("mem_mb", 1500)),
           "user": os.environ.get("SCBUILD_AGENT", os.environ.get("USER", "?")),
           "log": None, "history": [[time.time(), "queued"]]}
    job["log"] = str(ctx.cfg.logs_dir / (job["id"] + ".log"))
    if snap["runner"] != "native-vm" and snap["resources"].get("retain_workspace"):
        job["pinned"] = {"reason": "build kind declares retain_workspace", "by": "profile", "at": time.time()}
    ctx.store.create(job)
    return job


def active_jobs(ctx, exclude=None):
    res = []
    for j in ctx.store.all():
        core.reconcile(ctx.store, j)
        if j["status"] in ("staging", "running") and j["id"] != exclude:
            res.append(j)
    return res


def _verify_now(ctx):
    return lambda job: verify_release(ctx, job["target"], job["id"])["ok"]


def _remove_workspace(ctx):
    def remove(job):
        if job["runner"] == "native-vm" and job.get("guest_dir"):
            ctx.vm.agent("rm-job", job["guest_dir"])
        elif job.get("mac_dir"):
            shutil.rmtree(job["mac_dir"], ignore_errors=True)
    return remove


def try_admit(ctx, job, log):
    """Under the scheduler lock, either admit (-> staging) or return reasons."""
    spec = core.BuildSpec(target=job["target"], kind=job["kind"], runner=job["runner"],
                          recipe=job["spec"]["recipe_path"], env=job["spec"]["env"],
                          resources=job["spec"]["resources"], exclusive=job["spec"]["exclusive"])
    with flock(ctx.cfg.locks_dir / "scheduler.lock"):
        running = active_jobs(ctx, exclude=job["id"])
        host = Host.facts(ctx.cfg, ctx.nas)
        guest = None
        if job["runner"] == "native-vm":
            try:
                ctx.vm.sync_agent()
                guest, _ = ctx.vm.facts()
            except ScbuildError as e:
                log("guest facts unavailable: %s" % e)
            need_nas = False
            if guest is not None:
                for inp in job["spec"]["inputs"]:
                    if not ctx.vm.agent("cas-has", inp["sha256"])["present"]:
                        need_nas = True
        else:
            need_nas = any(not (ctx.cfg.home / "cache" / "cas" / i["sha256"][:2] / i["sha256"]).exists()
                           for i in job["spec"]["inputs"])
        declared = spec.disk_gb
        effective, note = lifecycle.disk_estimate(ctx.cfg, spec.target, spec.kind, declared)
        if effective != declared:
            spec.resources = dict(spec.resources, disk_gb=effective)
        ok, reasons = core.admission(ctx.cfg, spec, running, host, guest, need_nas)
        disk_short = [r for r in reasons if r.startswith("guest disk")]
        if not ok and disk_short and guest is not None:
            # B-BLD-13: reclaim eligible archived workspaces (oldest first) before waiting.
            committed = sum(float(j.get("disk_gb", 0)) for j in running if j["runner"] == "native-vm")
            short = spec.disk_gb + ctx.cfg.guest_reserve_gb - (guest.free_gb - committed)
            freed = lifecycle.reclaim_for_space(ctx, short, log, _verify_now(ctx), _remove_workspace(ctx),
                                                exclude={job["id"]})
            if freed > 0:
                guest, _ = ctx.vm.facts()
                ok, reasons = core.admission(ctx.cfg, spec, running, host, guest, need_nas)
        if note:
            job = ctx.store.load(job["id"])
            job["disk_estimate"] = {"declared_gb": declared, "effective_gb": effective, "note": note}
            ctx.store.save(job)
        if ok:
            native_after = len([j for j in running if j["runner"] == "native-vm"]) + 1
            mj = core.make_jobs_for(spec, guest.cpus if guest else os.cpu_count(), native_after)
            job = ctx.store.load(job["id"])
            job["disk_gb"] = spec.disk_gb
            ctx.store.transition(job, "staging", controller_pid=os.getpid(), make_jobs=mj,
                                 admitted={"host": host.__dict__, "guest": guest.__dict__ if guest else None,
                                           "concurrent": [j["id"] for j in running]})
        return ok, reasons


class Cancelled(Exception):
    pass


def run_job(ctx, job_id, foreground=False, wait=True):
    job = ctx.store.load(job_id)
    logf = open(job["log"], "ab", buffering=0)

    def log(msg):
        line = ("[scbuild %s] %s\n" % (time.strftime("%H:%M:%S"), msg)).encode()
        logf.write(line)
        if foreground:
            sys.stdout.buffer.write(line)
            sys.stdout.flush()

    state = {"cancel": False, "proc": None}

    def on_term(signum, frame):
        state["cancel"] = True
        log("cancellation requested (signal %d)" % signum)
        if state["proc"] is not None:
            try:
                if job["runner"] == "native-vm":
                    r = ctx.vm.agent("kill", "/build/jobs/" + job["id"], check=False)
                    log("guest kill: %s" % r)
                else:
                    os.killpg(state["proc"].pid, signal.SIGTERM)
            except Exception as e:      # keep going; status still recorded
                log("kill error: %s" % e)
        if job["status"] == "queued":
            raise Cancelled()

    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGINT, on_term)
    ctx.store.transition(job, "queued", controller_pid=os.getpid())
    build_source = job.get("spec", {}).get("source") or job["git"]
    log("job %s: %s %s via %s (source %s%s)" % (job["id"], job["target"], job["kind"], job["runner"],
                                               build_source["commit"][:12], " dirty" if build_source["dirty"] else ""))
    try:
        while True:
            ok, reasons = try_admit(ctx, job, log)
            job = ctx.store.load(job_id)
            if ok:
                break
            if not wait:
                ctx.store.transition(job, "refused", reasons=reasons)
                log("refused: " + "; ".join(reasons))
                return 75
            job = ctx.store.load(job_id)
            res = job["spec"]["resources"]
            job["queue"] = lifecycle.queue_report(job, reasons, float(res.get("disk_gb", 10)), int(res.get("mem_mb", 1500)))
            ctx.store.save(job)
            log("queued %ds, blocked by %s: %s" % (job["queue"]["waited_s"], ", ".join(job["queue"]["blocking"]),
                                                  "; ".join(reasons)))
            for _ in range(15):
                time.sleep(1)
                if state["cancel"]:
                    raise Cancelled()
        log("admitted with %d compilation jobs; concurrent: %s" % (job["make_jobs"],
                                                                   job["admitted"]["concurrent"] or "none"))
        if job["runner"] == "native-vm":
            rc = run_native(ctx, job, log, state)
        else:
            rc = run_mac(ctx, job, log, state)
        job = ctx.store.load(job_id)
        try:
            gb = lifecycle.record_peak(ctx.cfg, job)
            if gb:
                log("measured peak storage %.1f GB (declared %.1f GB)" % (gb, float(job.get("disk_gb", 0))))
        except (OSError, ValueError) as e:
            log("peak measurement not recorded: %s" % e)
        if state["cancel"]:
            ctx.store.transition(job, "cancelled", exit_code=rc, finished=time.time())
            log("cancelled")
            return 130
        result = job.get("result") or {}
        ver = result.get("verification")
        if rc == 0 and ver is not None and not ver["required_pass"]:
            ctx.store.transition(job, "failed", exit_code=rc, finished=time.time(),
                                 failure="verification of required groups failed")
            log("FAILED verification: %s" % ver["groups"])
            return 3
        if rc != 0:
            ctx.store.transition(job, "failed", exit_code=rc, finished=time.time())
            log("FAILED with exit code %d" % rc)
            return rc
        missing = core.success_evidence(dict(result, exit_code=rc), job.get("artifact_sums"))
        if missing:
            ctx.store.transition(job, "failed", exit_code=rc, finished=time.time(),
                                 failure="no successful compilation evidence: " + "; ".join(missing))
            log("FAILED: exit 0 without compilation evidence (%s)" % "; ".join(missing))
            return 4
        ctx.store.transition(job, "succeeded", exit_code=0, finished=time.time())
        log("succeeded; verification groups: %s" % (ver["groups"] if ver else "none"))
        if not job["spec"].get("no_archive") and not os.environ.get("SCBUILD_NO_ARCHIVE"):
            try:
                archive_job(ctx, ctx.store.load(job_id), log)
            except ScbuildError as e:
                log("archive deferred: %s (run: scbuild archive %s --job %s)" % (e, job["target"], job["id"]))
            else:
                # B-BLD-13: reclaim after an independent NAS re-verification, unless pinned.
                if not lifecycle.reclaim(ctx, job_id, log, "after archive", _verify_now(ctx), _remove_workspace(ctx)):
                    log("workspace retained: %s" % lifecycle.eligible(ctx.store.load(job_id))[1])
        return 0
    except Cancelled:
        job = ctx.store.load(job_id)
        ctx.store.transition(job, "cancelled", finished=time.time())
        log("cancelled before start")
        return 130
    except ScbuildError as e:
        job = ctx.store.load(job_id)
        if job["status"] not in core.TERMINAL:
            ctx.store.transition(job, "failed", failure=str(e), finished=time.time())
        log("FAILED: %s" % e)
        return 1
    finally:
        try:
            if (job["runner"] == "native-vm" and failed_workspace(job) and
                    not job["spec"].get("no_archive") and not os.environ.get("SCBUILD_NO_ARCHIVE")):
                archive_failed_workspace(ctx, job_id, log)
        except (OSError, ScbuildError, subprocess.SubprocessError) as exc:
            log("diagnostic archive deferred, workspace retained: %s (retry: scbuild archive %s --job %s)"
                % (exc, job["target"], job_id))
        logf.close()


def run_native(ctx, job, log, state):
    snap = job["spec"]
    rootfs = ctx.catalogue.get(ctx.environments[snap["env"]]["rootfs"])
    if rootfs is None or rootfs.sha256 != snap["env_sha256"]:
        # reproduction of an older environment: stage it by hash
        rootfs = next((e for e in ctx.catalogue.values() if e.sha256 == snap["env_sha256"]), None)
        if rootfs is None:
            raise ScbuildError("environment rootfs %s not in catalogue" % snap["env_sha256"])
    stage_to_vm(ctx, rootfs, log)
    ctx.vm.agent("env-install", snap["env"], rootfs.sha256)
    for inp in snap["inputs"]:
        e = next((x for x in ctx.catalogue.values() if x.sha256 == inp["sha256"]), None)
        if e is None:
            raise ScbuildError("input %s (%s) not in catalogue" % (inp["id"], inp["sha256"]))
        log("input %s: %s" % (inp["id"], stage_to_vm(ctx, e, log)))
    jd = "/build/jobs/" + job["id"]
    gjob = {"id": job["id"], "env": snap["env"], "env_sha256": snap["env_sha256"], "inputs": snap["inputs"],
            "binds": snap["binds"], "env_vars": snap["env_vars"], "hostname": snap["hostname"],
            "make_jobs": job["make_jobs"], "expect": snap["expect"], "network": snap.get("network", False)}
    ctx.vm.sh("set -e; mkdir -p %s; cat > %s/job.json" % (jd, jd), input=json.dumps(gjob).encode())
    ctx.vm.sh("cat > %s/recipe.sh" % jd, input=snap["recipe_text"].encode())
    ctx.store.transition(job, "running", started=time.time(), guest_dir=jd)
    if state["cancel"]:
        return 130
    logfd = open(job["log"], "ab")
    p = ctx.vm.popen("setsid python3 /build/manifests/scbuild-guest.py run %s" % jd,
                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    state["proc"] = p
    for line in p.stdout:
        logfd.write(line)
        logfd.flush()
        if os.environ.get("SCBUILD_FOREGROUND") == "1":
            sys.stdout.buffer.write(line)
            sys.stdout.flush()
    rc = p.wait()
    r = ctx.vm.sh("cat %s/result.json 2>/dev/null || true" % jd).stdout.decode()
    sums = ctx.vm.sh("cat %s/artifacts/SHA256SUMS 2>/dev/null || true" % jd).stdout.decode()
    job = ctx.store.load(job["id"])
    job["result"] = json.loads(r) if r.strip() else None
    job["artifact_sums"] = core.parse_sha256sums(sums)
    ctx.store.save(job)

    # Fail closed if the guest did not produce a valid result.
    if job["result"] is None:
        log("ERROR: guest result.json missing")
        return rc or 1

    guest_rc = job["result"].get("exit_code")
    if not isinstance(guest_rc, int):
        log("ERROR: invalid guest exit code")
        return rc or 1

    if guest_rc != 0:
        log("ERROR: guest reported exit code %d" % guest_rc)
        return guest_rc

    if not job["artifact_sums"]:
        log("ERROR: no build artifacts produced")
        return rc or 1

    return rc


def run_mac(ctx, job, log, state):
    snap = job["spec"]
    wd = ctx.cfg.mac_scratch / "jobs" / job["id"]
    art = wd / "artifacts"
    art.mkdir(parents=True)
    env = {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
           "HOME": os.environ["HOME"], "LANG": "C", "LC_ALL": "C",
           "SCBUILD_JOB_ID": job["id"], "SCBUILD_ARTIFACTS": str(art), "SCBUILD_WORK": str(wd),
           "SCBUILD_REPO": str(core.REPO_ROOT), "SCBUILD_JOBS": str(job["make_jobs"])}
    for inp in snap["inputs"]:
        e = next(x for x in ctx.catalogue.values() if x.sha256 == inp["sha256"])
        p = stage_to_mac(ctx, e, log)
        env["SCBUILD_INPUT_" + inp["id"].upper().replace("-", "_").replace(".", "_")] = str(p)
    env.update({k: str(v) for k, v in snap["env_vars"].items()})
    (wd / "recipe.sh").write_text(snap["recipe_text"])
    ctx.store.transition(job, "running", started=time.time(), mac_dir=str(wd))
    logfd = open(job["log"], "ab")
    t0 = time.time()
    p = subprocess.Popen(["/bin/bash", str(wd / "recipe.sh")], cwd=wd, env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, start_new_session=True)
    state["proc"] = p
    peak_mem_level = 100
    for line in p.stdout:
        logfd.write(line)
        logfd.flush()
        peak_mem_level = min(peak_mem_level, Host.memory_level())
    rc = p.wait()
    g = guest_module()
    ver = None
    if rc == 0:
        sums = []
        for f in sorted(art.rglob("*")):
            if f.is_file() and f.name != "SHA256SUMS":
                sums.append("%s  %s" % (core.sha256_path(f), f.relative_to(art)))
        (art / "SHA256SUMS").write_text("\n".join(sums) + "\n")
        if snap["expect"]:
            ver = g.check_expectations(wd, snap["expect"])
    job = ctx.store.load(job["id"])
    job["result"] = {"exit_code": rc, "build_seconds": round(time.time() - t0, 1), "verification": ver,
                     "min_host_memory_level": peak_mem_level, "workspace_bytes": g.dir_size(wd)}
    job["artifact_sums"] = core.parse_sha256sums((art / "SHA256SUMS").read_text()) if rc == 0 else {}
    ctx.store.save(job)
    if ver:
        for c in ver["checks"]:
            log("verify %-6s %-28s %s" % (c["group"], c["file"], "PASS" if c["pass"] else "DIFF"))
    return rc


# ------------------------------------------------------------------ manifests and archive


def build_manifest(ctx, job):
    snap = dict(job["spec"])
    return {
        "schema": 1, "build_id": job["id"], "target": job["target"], "kind": job["kind"],
        "runner": job["runner"], "created": job["created"], "finished": job.get("finished"),
        "git": job["git"], "profile": {"path": snap["profile_path"], "sha256": snap["profile_sha256"]},
        "source": snap.get("source", job["git"]),
        "recipe": {"path": snap["recipe_path"], "sha256": snap["recipe_sha256"]},
        "environment": {"id": snap.get("env"), "rootfs_sha256": snap.get("env_sha256"),
                        "definition": snap.get("env_definition")},
        "inputs": [{"id": i["id"], "sha256": i["sha256"], "size": i["size"]} for i in snap["inputs"]],
        "parameters": {"env_vars": snap["env_vars"], "make_jobs": job.get("make_jobs"),
                       "binds": snap["binds"], "hostname": snap["hostname"]},
        "artifacts": job.get("artifact_sums", {}), "verification": (job.get("result") or {}).get("verification"),
        "metrics": {k: v for k, v in (job.get("result") or {}).items() if k != "verification"},
        "admission": job.get("admitted"), "reproduction_of": job.get("origin"),
        "spec": snap,
    }


def release_rel(job):
    return "releases/%s/%s" % (job["target"], job["id"])


def archive_job(ctx, job, log=print):
    if job["status"] != "succeeded":
        raise ScbuildError("job %s is %s; only succeeded builds are archived" % (job["id"], job["status"]))
    missing = core.success_evidence(job.get("result"), job.get("artifact_sums"))
    if missing:
        raise ScbuildError("No valid successful compilation evidence: %s (%s)" % (job["id"], "; ".join(missing)))
    with flock(ctx.cfg.locks_dir / ("archive-%s.lock" % job["id"])):
        return _archive_locked(ctx, ctx.store.load(job["id"]), log)


def _archive_locked(ctx, job, log):
    if job.get("archived"):
        raise ScbuildError("job %s is already archived" % job["id"])
    if not ctx.nas.reachable():
        raise ScbuildError("NAS unreachable")
    rel = release_rel(job)
    manifest = build_manifest(ctx, job)
    mbytes = (json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode()
    t0 = time.time()
    # 1. artifacts: stream tar from the worker into a .partial directory on the NAS
    dest = ctx.nas.path(rel)
    qd = shlex.quote(dest)
    if ctx.nas.sh("test -e %s" % qd, check=False).returncode == 0:
        raise ScbuildError("release %s already exists on the NAS; archives are never overwritten" % rel)
    # A unique partial directory per attempt: a concurrent or crashed attempt is never removed or reused.
    qp = shlex.quote("%s.partial-%s" % (dest, os.urandom(6).hex()))
    ctx.nas.sh("set -e; umask 077; mkdir -p \"$(dirname %s)\"; mkdir %s" % (qd, qp))
    if job["runner"] == "native-vm":
        src = ctx.vm.popen("python3 /build/manifests/scbuild-guest.py tar-out %s artifacts" % job["guest_dir"],
                           stdout=subprocess.PIPE)
    else:
        src = subprocess.Popen(["tar", "-cf", "-", "-C", job["mac_dir"], "artifacts"], stdout=subprocess.PIPE)
    r = subprocess.run(ctx.nas._ssh() + ["tar -xf - -C %s" % qp], stdin=src.stdout,
                       capture_output=True)
    src.stdout.close()
    src.wait()
    if r.returncode or src.returncode:
        raise ScbuildError("artifact transfer failed: %s" % r.stderr.decode()[-800:])
    # 2. provenance next to the artifacts
    for name, data in (("manifest.json", mbytes), ("recipe.sh", job["spec"]["recipe_text"].encode()),
                       ("profile.toml", job["spec"]["profile_text"].encode())):
        ctx.nas.sh("cat > %s/%s" % (qp, name), input=data)
    # 3. independent verification on the NAS, by the NAS's own sha256sum
    v = ctx.nas.sh("cd %s/artifacts && sha256sum -c SHA256SUMS >/dev/null && echo OK; "
                   "sha256sum ../manifest.json | cut -d' ' -f1" % qp, check=False)
    lines = v.stdout.decode().split()
    import hashlib
    msha = hashlib.sha256(mbytes).hexdigest()
    remote_sums = ctx.nas.sh("cat %s/artifacts/SHA256SUMS" % qp).stdout.decode()
    listed = set(core.parse_sha256sums(remote_sums))
    present = set(ctx.nas.sh("cd %s/artifacts && find . -type f ! -name SHA256SUMS | sed 's|^\\./||'" % qp)
                  .stdout.decode().split())
    if v.returncode or not lines or lines[0] != "OK" or lines[-1] != msha \
            or core.parse_sha256sums(remote_sums) != job["artifact_sums"] or listed != present:
        raise ScbuildError("NAS verification failed for %s: %s" % (rel, v.stdout.decode()[-400:]))
    # Publish without overwriting: rename only if the release directory still does not exist.
    ctx.nas.sh("set -e; test ! -e %s; mv %s %s; chmod -R a-w %s" % (qd, qp, qd, qd))
    elapsed = time.time() - t0
    total = sum(int(x) for x in ctx.nas.sh("find %s -type f -exec stat -c %%s {} +" % qd).stdout.decode().split())
    receipt = {"schema": 1, "build_id": job["id"], "target": job["target"], "nas_host": ctx.cfg.nas_host,
               "nas_path": dest, "manifest_sha256": msha, "artifacts": job["artifact_sums"],
               "verified_by": "NAS sha256sum -c of every artifact plus manifest digest",
               "verified_at": time.time(), "bytes": total, "transfer_seconds": round(elapsed, 1),
               "transfer_mb_s": round(total / 1e6 / max(elapsed, 0.001), 1)}
    rbytes = (json.dumps(receipt, indent=1, sort_keys=True) + "\n").encode()
    ctx.nas.sh("chmod u+w %s && cat > %s/archive-receipt.json && chmod a-w %s %s/archive-receipt.json"
               % (qd, qd, qd, qd), input=rbytes)
    (ctx.cfg.receipts_dir / (job["id"] + ".json")).write_bytes(rbytes)
    job = ctx.store.load(job["id"])
    job["archived"] = receipt
    ctx.store.save(job)
    log("archived %s to %s:%s (%s, %.1f MB/s), verified on NAS" % (job["id"], ctx.cfg.nas_host, dest,
                                                                     human(total), receipt["transfer_mb_s"]))
    return receipt


def verify_release(ctx, target, build_id):
    import hashlib

    rel = "releases/%s/%s" % (target, build_id)
    q = shlex.quote(ctx.nas.path(rel))

    def read(name):
        return ctx.nas.sh("cat %s/%s" % (q, name)).stdout

    manifest_bytes = read("manifest.json")
    manifest = json.loads(manifest_bytes)
    receipt = json.loads(read("archive-receipt.json"))
    sums = core.parse_sha256sums(
        read("artifacts/SHA256SUMS").decode()
    )
    present = set(ctx.nas.sh("cd %s/artifacts && find . -type f ! -name SHA256SUMS | sed 's|^\\./||'" % q)
                  .stdout.decode().split())

    msha = hashlib.sha256(manifest_bytes).hexdigest()

    identity_ok = (
        manifest.get("target") == target
        and manifest.get("build_id") == build_id
        and receipt.get("target") == target
        and receipt.get("build_id") == build_id
    )

    manifest_ok = msha == receipt["manifest_sha256"]
    inventory_ok = (
        bool(sums)
        and sums == manifest["artifacts"]
        and sums == receipt["artifacts"]
        and set(sums) == present            # no unlisted or missing files
    )

    r = ctx.nas.sh(
        "cd %s/artifacts && sha256sum -c SHA256SUMS" % q,
        check=False
    )

    hashes_ok = r.returncode == 0

    return {
        "release": rel,
        "identity_matches": identity_ok,
        "artifacts_failed": 0 if hashes_ok else None,
        "artifact_checks_passed": hashes_ok,
        "manifest_matches_receipt": manifest_ok,
        "artifacts_match_receipt": inventory_ok,
        "ok": identity_ok and hashes_ok and manifest_ok and inventory_ok,
        "verification": manifest.get("verification")
    }


# ------------------------------------------------------------------ commands


def cmd_targets(ctx, a):
    for p in ctx.profiles.values():
        if p.kind == "component":
            c = p.data["component"]
            print("%-10s %-10s %-8s component %-31s builds: %s" % (
                p.id[:10], c["name"][:10], c["arch"][:8], c.get("version", "-"),
                ", ".join("%s(%s)" % (k, b.runner) for k, b in sorted(p.builds.items()))))
            continue
        d = p.data["device"]
        print("%-10s %-10s %-8s kernel %-34s builds: %s" % (
            p.id, d["name"], d["soc"], p.data["kernel"].get("release", p.data["kernel"]["version"]),
            ", ".join("%s(%s)" % (k, b.runner) for k, b in sorted(p.builds.items()))))
        if a.verbose:
            print("    aliases: %s  openwrt: %s  acceleration: %s" % (
                ", ".join(p.aliases), p.data["openwrt"].get("version"), p.data["acceleration"].get("provider")))


def cmd_status(ctx, a):
    st = ctx.vm.status()
    print("build VM %s (LIMA_HOME=%s): %s" % (ctx.cfg.instance, ctx.cfg.lima_home, st))
    if st == "Running":
        ctx.vm.sync_agent()
        g, raw = ctx.vm.facts()
        print("  guest: %d CPUs, %d/%d MB memory available, %.1f GB disk free, load %.2f"
              % (g.cpus, g.mem_available_mb, g.mem_total_mb, g.free_gb, raw["load"][0]))
        print("  toolchains ready: %s" % (", ".join(raw["toolchains"]) or "none"))
    h = Host.facts(ctx.cfg, ctx.nas)
    print("host: %.1f GB free under %s, macOS memory %d%% free, load %.2f"
          % (h.free_gb, ctx.cfg.home, h.memory_level, os.getloadavg()[0]))
    print("NAS %s: %s" % (ctx.cfg.nas_host, "reachable" if h.nas_ok else "UNREACHABLE"))
    for vm in Host.other_vms():
        print("  other: %s" % " ".join("%s=%s" % kv for kv in vm.items()))
    act = active_jobs(ctx)
    print("active jobs: %s" % (", ".join("%s(%s)" % (j["id"], j["status"]) for j in act) or "none"))
    for j in ctx.store.all():
        core.reconcile(ctx.store, j)
        q = j.get("queue")
        if j["status"] == "queued" and q:
            print("queued: %s for %dm, blocked by %s; needs disk %.1f GB + reserve, memory %d MB (%s)"
                  % (j["id"], (time.time() - q["since"]) // 60, ", ".join(q["blocking"]),
                     q["required"]["disk_gb"], q["required"]["mem_mb"], "; ".join(q["reasons"])))
    locks = sorted(ctx.cfg.locks_dir.glob("device-*.json"))
    for l in locks:
        print("device lock: %s" % l.read_text().strip())


def cmd_jobs(ctx, a):
    jobs = ctx.store.all()
    if not a.all:
        jobs = jobs[-a.limit:]
    print("%-46s %-11s %-6s %8s  %s" % ("JOB", "STATUS", "JOBS", "SECONDS", "VERIFY / NOTE"))
    for j in jobs:
        core.reconcile(ctx.store, j)
        r = j.get("result") or {}
        v = r.get("verification")
        note = ",".join("%s=%s" % (k, "ok" if ok else "DIFF") for k, ok in sorted(v["groups"].items())) if v else \
            (j.get("failure") or "; ".join(j.get("reasons", [])) or "")
        if j.get("archived"):
            note += " archived"
        if j.get("pinned"):
            note += " pinned(%s)" % j["pinned"].get("reason", "")
        if j.get("reclaimed"):
            note += " reclaimed"
        q = j.get("queue")
        if j["status"] == "queued" and q:
            note = "queued %dm, blocked by %s; needs disk %.1f GB, memory %d MB" % (
                (time.time() - q["since"]) // 60, ", ".join(q["blocking"]), q["required"]["disk_gb"],
                q["required"]["mem_mb"])
        print("%-46s %-11s %-6s %8s  %s" % (j["id"], j["status"], j.get("make_jobs", "-"),
                                            r.get("build_seconds", "-"), note))


def cmd_logs(ctx, a):
    job = ctx.store.load(a.job)
    p = Path(job["log"])
    if not a.follow:
        sys.stdout.write(p.read_text(errors="replace") if p.exists() else "")
        return 0
    with open(p, "r", errors="replace") as f:
        while True:
            line = f.readline()
            if line:
                sys.stdout.write(line)
                continue
            job = ctx.store.load(a.job)
            if job["status"] in core.TERMINAL:
                return 0
            time.sleep(1)


def cmd_cancel(ctx, a):
    job = core.reconcile(ctx.store, ctx.store.load(a.job))
    if job["status"] in core.TERMINAL:
        if job["status"] == "interrupted" and job["runner"] == "native-vm" and job.get("guest_dir"):
            print(ctx.vm.agent("kill", job["guest_dir"], check=False))
        print("%s is already %s" % (job["id"], job["status"]))
        return 0
    os.kill(int(job["controller_pid"]), signal.SIGTERM)
    for _ in range(120):
        time.sleep(0.5)
        job = ctx.store.load(a.job)
        if job["status"] in core.TERMINAL:
            break
    print("%s: %s" % (job["id"], job["status"]))
    return 0 if job["status"] in core.TERMINAL else 1


def start_build(ctx, profile, kind, background, wait, origin=None, snap=None):
    if snap is None:
        snap = snapshot_spec(ctx, profile, profile.build(kind))
    job = create_job(ctx, snap, origin=origin)
    if background:
        lf = open(job["log"], "ab")
        p = subprocess.Popen([sys.executable, "-I", str(core.PLATFORM_DIR / "scbuild.py"), "_run", job["id"]]
                             + ([] if wait else ["--no-wait"]),
                             stdin=subprocess.DEVNULL, stdout=lf, stderr=lf, start_new_session=True,
                             env=dict(os.environ, SCBUILD_FOREGROUND="0"))
        job["controller_pid"] = p.pid
        ctx.store.save(job)
        print(job["id"])
        return 0
    os.environ["SCBUILD_FOREGROUND"] = "1"
    rc = run_job(ctx, job["id"], foreground=True, wait=wait)
    print("job %s: %s" % (job["id"], ctx.store.load(job["id"])["status"]))
    return rc


def cmd_build(ctx, a):
    if a.source_worktree:
        from .submission import Source
        source = Source(ctx.cfg, a.source_worktree)
        p = source.profile(ctx, a.target, a.kind)
        snap = snapshot_spec(ctx, p, p.build(a.kind), source=source)
        return start_build(ctx, p, a.kind, a.background, not a.no_wait, snap=snap)
    p = core.resolve_target(ctx.profiles, a.target)
    return start_build(ctx, p, a.kind, a.background, not a.no_wait)


def cmd_prepare(ctx, a):
    p = core.resolve_target(ctx.profiles, a.target)
    for name, state in prepare(ctx, p, [a.kind] if a.kind else None):
        print("%-44s %s" % (name, state))


def latest_job(ctx, target, status="succeeded"):
    js = [j for j in ctx.store.all() if j["target"] == target and j["status"] == status]
    if not js:
        raise ScbuildError("no %s job for %s" % (status, target))
    return js[-1]


def cmd_archive(ctx, a):
    p = core.resolve_target(ctx.profiles, a.target)
    if a.job:
        jobs = [ctx.store.load(a.job)]
    else:
        jobs = [j for j in ctx.store.all() if j["target"] == p.id and j["status"] == "succeeded"
                and not j.get("archived") and not failed_workspace(j)]
    if not jobs:
        print("nothing to archive for %s" % p.id)
    for j in jobs:
        if j.get("archived") and not a.job:
            continue
        if a.job and j["target"] != p.id:
            raise ScbuildError("job target differs")
        if a.job and failed_workspace(j) and j["runner"] == "native-vm":
            archive_failed_workspace(ctx, j["id"], print)
        else:
            archive_job(ctx, j)
            if j["runner"] == "native-vm":
                lifecycle.reclaim(ctx, j["id"], print, "after archive", _verify_now(ctx), _remove_workspace(ctx))


def cmd_verify(ctx, a):
    p = core.resolve_target(ctx.profiles, a.target)
    r = verify_release(ctx, p.id, a.build_id)
    print(json.dumps({k: v for k, v in r.items() if k != "verification"}, indent=1))
    if r.get("verification"):
        print("build verification groups: %s" % r["verification"]["groups"])
    return 0 if r["ok"] else 1


def cmd_reproduce(ctx, a):
    p = core.resolve_target(ctx.profiles, a.target)
    q = shlex.quote(ctx.nas.path("releases/%s/%s/manifest.json" % (p.id, a.build_id)))
    manifest = json.loads(ctx.nas.sh("cat %s" % q).stdout.decode())
    snap = manifest["spec"]
    if snap.get("target") != p.id or snap.get("kind") != manifest["kind"]:
        raise ScbuildError("archived reproduction target/kind differs")
    print("reproducing archived source, profile and recipe from %s" % a.build_id)
    snap = dict(snap)
    snap["no_archive"] = not a.archive
    os.environ["SCBUILD_NO_ARCHIVE"] = "" if a.archive else "1"
    rc = start_build(ctx, p, manifest["kind"], False, True, origin=a.build_id, snap=snap)
    job = [j for j in ctx.store.all() if j.get("origin") == a.build_id][-1]
    report = compare_builds(manifest["artifacts"], job.get("artifact_sums", {}))
    report.update({"original": a.build_id, "reproduction": job["id"], "status": job["status"],
                   "verification": (job.get("result") or {}).get("verification", {}) and
                   job["result"]["verification"]["groups"]})
    out = ctx.cfg.receipts_dir / ("reproduce-%s.json" % job["id"])
    out.write_text(json.dumps(report, indent=1, sort_keys=True))
    print(json.dumps({k: report[k] for k in ("identical", "different", "missing", "extra", "bit_identical",
                                             "verification")}, indent=1))
    print("report: %s" % out)
    return rc


def compare_builds(a, b):
    same = sorted(k for k in a if b.get(k) == a[k])
    diff = sorted(k for k in a if k in b and b[k] != a[k])
    missing = sorted(k for k in a if k not in b)
    extra = sorted(k for k in b if k not in a)
    return {"identical": same, "different": diff, "missing": missing, "extra": extra,
            "bit_identical": not diff and not missing and not extra}


def failed_workspace(job):
    # Early guest runners sometimes reported success despite a failed sandbox
    # start. Keep the original result and never publish it as a release.
    result = job.get("result") or {}
    return job["status"] in ("failed", "cancelled", "interrupted", "refused") or (
        job["status"] == "succeeded" and not job.get("archived") and
        not job.get("artifact_sums") and result.get("build_seconds") == 0 and
        isinstance(result.get("exit_code"), int) and result["exit_code"] != 0)


def reclaim_failed(ctx, job, evidence):
    # Caller holds the workspace lock and has verified the diagnostic archive.
    _remove_workspace(ctx)(job)
    job["cleaned"] = time.time()
    job["reclaimed"] = {"at": job["cleaned"], "why": "failed build, evidence " + evidence,
                        "bytes": (job.get("result") or {}).get("workspace_bytes", 0)}
    ctx.store.save(job)


def archive_failed_workspace(ctx, job_id, log):
    with lifecycle.workspace_lock(ctx.cfg, job_id):
        job = ctx.store.load(job_id)
        if (job.get("runner") != "native-vm" or not job.get("guest_dir") or
                job.get("cleaned") or job.get("pinned") or not failed_workspace(job)):
            return
        if job["guest_dir"] != "/build/jobs/" + job_id:
            raise ScbuildError("unexpected job directory")
        rel = "evidence/build-failures/" + job["target"]
        # A deferred archive appends its error to the live console. Retry the
        # original bytes even if the NAS already accepted the log before failing.
        console = ctx.cfg.jobs_dir / job_id / "failed-console.log"
        if not console.exists():
            partial = console.with_suffix(".tmp")
            shutil.copyfile(job["log"], partial)
            partial.replace(console)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Preserve the normal output area and diagnostics, never work/ or
            # private signing inputs. Inputs and recipe are in the controller snapshot.
            guest = root / "guest.tar.zst"
            with guest.open("wb") as out:
                ctx.vm.sh("set -e; cd " + shlex.quote(job["guest_dir"]) +
                          "; test ! -e guest.pgid; set -- job.json recipe.sh; "
                          'for f in artifacts result.json work/output/.config work/tree/openwrt/.config; do '
                          '[ ! -e "$f" ] || set -- "$@" "$f"; done; tar --zstd -cf - "$@"',
                          stdout=out)
            controller = root / "controller.tar.zst"
            (root / "selection.txt").write_text(
                "Guest outputs, recipe and job diagnostics. Not a full-workspace backup. "
                "Rebuild work/ from the inputs and environment in job.json.\n")
            os.utime(root / "selection.txt", (0, 0))
            subprocess.run(["tar", "--zstd", "-cf", str(controller), "-C", str(root), "selection.txt",
                            "-C", str(ctx.cfg.jobs_dir / job_id), "job.json"], check=True)
            for suffix, path in (("guest.tar.zst", guest), ("controller.tar.zst", controller),
                                 ("console.log", console)):
                dest = rel + "/" + job_id + "-" + suffix
                digest = core.sha256_path(path)
                with path.open("rb") as src:
                    ctx.nas.put_stream(dest, src, digest)
                if ctx.nas.sha256(dest) != digest:
                    raise ScbuildError("NAS verification failed: " + dest)
        reclaim_failed(ctx, job, rel)
        console.unlink(missing_ok=True)
        log("%s: diagnostics verified on NAS, workspace reclaimed" % job_id)


def cmd_clean(ctx, a):
    p = core.resolve_target(ctx.profiles, a.target)
    plan = []
    for j in ctx.store.all():
        core.reconcile(ctx.store, j)
        if j["target"] != p.id or j.get("cleaned") or (a.job and j["id"] not in a.job):
            continue
        if j.get("pinned"):
            plan.append((j, "KEEP: pinned (%s)" % j["pinned"].get("reason", "")))
        elif j["status"] == "succeeded" and not failed_workspace(j):
            ok, why = lifecycle.eligible(j)
            plan.append((j, "reclaim: archived" if ok else "KEEP: %s" % why))
        elif failed_workspace(j):
            if not a.include_failed:
                plan.append((j, "KEEP: %s (use --include-failed)" % j["status"]))
            elif not a.job or not a.evidence:
                plan.append((j, "KEEP: --job reclaims a failed job only with --evidence"))
            elif a.evidence and not all(ctx.nas.exists("%s/%s-%s" % (a.evidence.strip("/"), j["id"], part))
                                        for part in ("console.log", "controller.tar.zst", "guest.tar.zst")):
                # B-BLD-13: a named failed job is reclaimed only once its evidence is on the NAS.
                plan.append((j, "KEEP: evidence not found under %s" % a.evidence))
            else:
                plan.append((j, "reclaim: %s" % j["status"]))
        else:
            plan.append((j, "KEEP: %s" % j["status"]))
    for j, what in plan:
        size = (j.get("result") or {}).get("workspace_bytes")
        print("%-46s %-36s %s" % (j["id"], what, human(size)))
    if not a.yes:
        print("dry run; add --yes to reclaim the listed workspaces")
        return 0
    for j, what in plan:
        if not what.startswith("reclaim"):
            continue
        if j["status"] == "succeeded" and not failed_workspace(j):
            # Same policy as automatic reclamation: re-verified on the NAS under the workspace lock.
            lifecycle.reclaim(ctx, j["id"], print, "scbuild clean", _verify_now(ctx), _remove_workspace(ctx))
            continue
        with lifecycle.workspace_lock(ctx.cfg, j["id"]):
            j = ctx.store.load(j["id"])
            if j.get("cleaned") or j.get("pinned") or j["status"] in lifecycle.ACTIVE:
                continue
            if failed_workspace(j):
                reclaim_failed(ctx, j, a.evidence)
        print("%s: reclaimed" % j["id"])


def cmd_pin(ctx, a):
    by = os.environ.get("SCBUILD_AGENT", os.environ.get("USER", "?"))
    if a.unpin:
        lifecycle.unpin(ctx.store, ctx.cfg, a.job)
        print("%s: unpinned" % a.job)
    else:
        if not a.reason:
            raise ScbuildError("pin needs --reason")
        lifecycle.pin(ctx.store, ctx.cfg, a.job, a.reason, by)
        print("%s: pinned (%s)" % (a.job, a.reason))


def cmd_doctor(ctx, a):
    rows = []

    def row(level, name, detail=""):
        rows.append((level, name, detail))

    row("PASS", "profiles", "%d registered: %s" % (len(ctx.profiles), ", ".join(sorted(ctx.profiles))))
    row("PASS", "catalogue", "%d entries" % len(ctx.catalogue))
    row("PASS" if shutil.which("limactl") else "FAIL", "limactl", shutil.which("limactl") or "missing")
    st = ctx.vm.status()
    row("PASS" if st == "Running" else "FAIL", "build VM", st)
    if st == "Running":
        ctx.vm.sync_agent()
        g, raw = ctx.vm.facts()
        row("PASS" if raw["bwrap"] else "FAIL", "bubblewrap in VM")
        t = ctx.vm.sh("bwrap --ro-bind / / --unshare-net --dev /dev --proc /proc true", check=False)
        row("PASS" if t.returncode == 0 else "FAIL", "sandbox user namespaces")
        row("PASS" if g.free_gb > 30 else "WARN", "guest disk", "%.1f GB free" % g.free_gb)
        for env in ctx.environments:
            ok = env in raw["toolchains"]
            row("PASS" if ok else "WARN", "toolchain %s" % env, "ready" if ok else "not installed (scbuild prepare)")
    h = Host.facts(ctx.cfg, ctx.nas)
    row("PASS" if h.free_gb > ctx.cfg.host_min_free_gb else "FAIL", "host disk", "%.1f GB free" % h.free_gb)
    row("PASS" if h.memory_level >= ctx.cfg.host_min_memory_level else "WARN", "host memory",
        "%d%% free" % h.memory_level)
    row("PASS" if h.nas_ok else "FAIL", "NAS", ctx.cfg.nas_host)
    if h.nas_ok and a.deep:
        for e in ctx.catalogue.values():
            got = ctx.nas.sha256(e.location) if ctx.nas.exists(e.location) else None
            row("PASS" if got == e.sha256 else "FAIL", "NAS object %s" % e.id, e.location)
    for p in ctx.profiles.values():
        for kind, s in p.builds.items():
            bad = core.lint_no_mutable_paths((core.REPO_ROOT / s.recipe).read_text() + p.path.read_text())
            row("PASS" if not bad else "FAIL", "no retired paths %s/%s" % (p.id, kind), ",".join(bad))
    for l in sorted(ctx.cfg.locks_dir.glob("device-*.json")):
        row("INFO", "device lock", l.read_text().strip())
    for level, name, detail in rows:
        print("%-5s %-40s %s" % (level, name, detail))
    return 1 if any(r[0] == "FAIL" for r in rows) else 0


def cmd_env(ctx, a):
    env = ctx.environments.get(a.env)
    if env is None:
        raise ScbuildError("unknown environment %s" % a.env)
    if a.action == "show":
        print(json.dumps(env, indent=1))
        return 0
    builder = env.get("builder")
    ctx.vm.sync_agent()
    if builder == "alpine-apkset":
        apkset = ctx.catalogue[env["apkset"]]
        stage_to_vm(ctx, apkset)
        r = ctx.vm.agent("env-build-alpine", a.env, apkset.sha256, timeout=3600)
        origin = apkset.id
    elif builder == "mmdebstrap":
        spec = {k: env[k] for k in ("suite", "snapshot", "mirror", "keyring", "packages")}
        r = ctx.vm.agent("env-build-debian", a.env, input=json.dumps(spec).encode(), timeout=7200)
        origin = "%s %s at %s" % (env["distribution"], env["suite"], env["snapshot"])
    else:
        raise ScbuildError("environment %s: unknown builder %s" % (a.env, builder))
    if r is None:
        raise ScbuildError("environment build failed; see the guest scratch log")
    print("built %s: %s (%s)" % (a.env, r["sha256"], human(r["size"])))
    lockfile = core.ENVIRONMENTS_DIR / a.env / "packages.lock"
    lockfile.write_text("\n".join(r["packages"]) + "\n")
    rel = "cas/sha256/%s/%s" % (r["sha256"][:2], r["sha256"])
    if not ctx.nas.exists(rel):
        src = ctx.vm.popen("cat %s" % shlex.quote(r["tarball"]), stdout=subprocess.PIPE)
        got = ctx.nas.put_stream(rel, src.stdout)
        src.wait()
        if got != r["sha256"]:
            raise ScbuildError("NAS copy hash mismatch %s" % got)
    entry = core.CatalogueEntry(id="env-%s-rootfs" % a.env, sha256=r["sha256"], size=r["size"],
                                kind="environment-rootfs", format="tar.zst",
                                description="%s worker root built from %s" % (a.env, origin),
                                origin="scbuild env build %s" % a.env)
    core.add_catalogue_entry(entry)
    ctx.vm.sh("mkdir -p /build/cache/cas/%s && cp %s /build/cache/cas/%s/%s.tmp && mv /build/cache/cas/%s/%s.tmp "
              "/build/cache/cas/%s/%s && date > /build/cache/cas/%s/%s.verified"
              % ((r["sha256"][:2], shlex.quote(r["tarball"])) + (r["sha256"][:2], r["sha256"]) * 4))
    print("catalogued %s; set rootfs = \"%s\" in %s/environment.toml" % (entry.id, entry.id, a.env))


def cmd_cas(ctx, a):
    if a.action == "register":
        if not ctx.nas.exists(a.nas_path or "cas/sha256/%s/%s" % (a.sha256[:2], a.sha256)):
            raise ScbuildError("object not on NAS")
        e = core.CatalogueEntry(id=a.id, sha256=a.sha256, size=a.size, kind=a.kind, description=a.desc,
                                origin=a.origin or "", nas_path=a.nas_path or "", format=a.format,
                                private=a.private)
        got = ctx.nas.sha256(e.location)
        if got != e.sha256:
            raise ScbuildError("NAS object hash %s does not match %s" % (got, e.sha256))
        core.add_catalogue_entry(e)
        print("registered %s (%s) verified on NAS" % (e.id, e.location))
    elif a.action == "add":
        f = Path(a.file)
        sha = core.sha256_path(f)
        rel = "cas/sha256/%s/%s" % (sha[:2], sha)
        if not ctx.nas.exists(rel):
            with open(f, "rb") as fh:
                ctx.nas.put_stream(rel, fh, expected_sha256=sha)
        e = core.CatalogueEntry(id=a.id, sha256=sha, size=f.stat().st_size, kind=a.kind, description=a.desc,
                                origin=a.origin or str(f.name), format=a.format, private=a.private)
        core.add_catalogue_entry(e)
        print("added %s %s" % (e.id, sha))
    elif a.action == "add-tree":
        d = Path(a.dir).resolve()
        if not d.is_dir():
            raise ScbuildError("%s is not a directory" % d)
        if a.id in ctx.catalogue:
            raise ScbuildError("catalogue id %s already exists" % a.id)
        env = dict(os.environ, COPYFILE_DISABLE="1")
        tar_cmd = ["tar", "-cf", "-"] + (["--no-xattrs"] if sys.platform == "darwin" else []) + ["-C", str(d.parent), d.name]
        src = subprocess.Popen(tar_cmd, stdout=subprocess.PIPE, env=env)
        sha, size = ctx.nas.ingest_stream(src.stdout)
        src.stdout.close()
        if src.wait() != 0:
            raise ScbuildError("tar of %s failed; object %s left in CAS is not registered" % (d, sha))
        e = core.CatalogueEntry(id=a.id, sha256=sha, size=size, kind=a.kind, description=a.desc,
                                origin=a.origin or d.name, format="tar", private=a.private)
        core.add_catalogue_entry(e)
        print("added %s %s %s" % (e.id, sha, human(size)))
    elif a.action == "add-git":
        g = git_state()
        if g["dirty"]:
            raise ScbuildError("add-git needs a clean, committed tree")
        path = (a.dir or ".").strip("/")
        commit = g["commit"]
        ident = a.id or "superconsole-src-%s" % commit[:12]
        if ident in ctx.catalogue:
            print("%s already catalogued" % ident)
            return 0
        src = subprocess.Popen(["git", "-C", str(core.REPO_ROOT), "archive", "--format=tar",
                                "--prefix=src/", commit, "--", path], stdout=subprocess.PIPE)
        sha, size = ctx.nas.ingest_stream(src.stdout)
        src.stdout.close()
        if src.wait() != 0:
            raise ScbuildError("git archive failed; object %s left in CAS is not registered" % sha)
        e = core.CatalogueEntry(id=ident, sha256=sha, size=size, kind=a.kind or "product-source",
                                description="git archive of %s at %s" % (path, commit),
                                origin="%s %s" % (g["repository"]["origin"], commit), format="tar",
                                private=a.private)
        core.add_catalogue_entry(e)
        print("added %s %s (%s at %s)" % (e.id, sha, path, commit[:12]))
    elif a.action == "list":
        for e in ctx.catalogue.values():
            print("%-44s %s %10s %-20s %s" % (e.id, e.sha256[:12], human(e.size), e.kind, e.location))


def cmd_lock(ctx, a):
    path = ctx.cfg.locks_dir / ("device-%s.json" % a.device)
    if a.action == "status":
        print(path.read_text() if path.exists() else "%s: unlocked" % a.device)
        return 0
    if a.action == "acquire":
        rec = {"device": a.device, "owner": a.owner, "purpose": a.purpose, "since": time.time(),
               "pid": os.getppid()}
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            print("LOCKED: %s" % path.read_text().strip())
            return 1
        os.write(fd, (json.dumps(rec, sort_keys=True) + "\n").encode())
        os.close(fd)
        print("acquired %s for %s" % (a.device, a.owner))
        return 0
    if a.action == "release":
        if not path.exists():
            print("%s: not locked" % a.device)
            return 0
        rec = json.loads(path.read_text())
        if rec["owner"] != a.owner and not a.force:
            print("held by %s; use --force only if that owner has agreed" % rec["owner"])
            return 1
        path.unlink()
        print("released %s" % a.device)
        return 0


def cmd_controller(ctx, a):
    f = core.controller_file(ctx.cfg)
    cur = core.controller_authority(ctx.cfg)
    if a.action == "show":
        print(json.dumps(cur, indent=1, sort_keys=True) if cur else "no controller authority recorded")
        return 0
    if not a.confirm:
        raise ScbuildError("claim changes which repository may run builds; repeat with --confirm")
    with flock(ctx.cfg.locks_dir / "scheduler.lock"):
        running = [j["id"] for j in active_jobs(ctx)]
        if running:
            raise ScbuildError("jobs active, claim refused: %s" % ", ".join(running))
        g = git_state()
        if g["dirty"]:
            raise ScbuildError("refusing to claim from a dirty repository")
        rec = {"schema": 1, "repository_path": str(core.REPO_ROOT.resolve()), "origin": g["repository"]["origin"],
               "commit": g["commit"], "controller_sha256": g["controller_sha256"], "since": time.time(),
               "claimed_by": a.by, "previous": cur}
        tmp = f.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n")
        os.replace(tmp, f)
    print("controller authority: %s at %s" % (rec["repository_path"], rec["commit"][:12]))
    return 0


def parser():
    ap = argparse.ArgumentParser(prog="scbuild", description="SuperConsole build controller")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    t = sub.add_parser("targets")
    t.add_argument("-v", "--verbose", action="store_true")
    d = sub.add_parser("doctor")
    d.add_argument("--deep", action="store_true", help="hash every catalogue object on the NAS")
    p = sub.add_parser("prepare")
    p.add_argument("target")
    p.add_argument("kind", nargs="?")
    b = sub.add_parser("build")
    b.add_argument("target")
    b.add_argument("kind")
    b.add_argument("--background", action="store_true")
    b.add_argument("--source-worktree", help="clean registered product worktree; read definitions from its HEAD commit")
    b.add_argument("--no-wait", action="store_true", help="refuse instead of queueing when busy")
    j = sub.add_parser("jobs")
    j.add_argument("--all", action="store_true")
    j.add_argument("--limit", type=int, default=20)
    l = sub.add_parser("logs")
    l.add_argument("job")
    l.add_argument("-f", "--follow", action="store_true")
    c = sub.add_parser("cancel")
    c.add_argument("job")
    ar = sub.add_parser("archive")
    ar.add_argument("target")
    ar.add_argument("--job")
    cl = sub.add_parser("clean")
    cl.add_argument("target")
    cl.add_argument("--yes", action="store_true")
    cl.add_argument("--include-failed", action="store_true")
    cl.add_argument("--job", action="append", help="limit to this job id (repeatable)")
    pn = sub.add_parser("pin", help="keep a workspace after archival (incremental, diagnostic work)")
    pn.add_argument("job")
    pn.add_argument("--reason")
    pn.add_argument("--unpin", action="store_true")
    cl.add_argument("--evidence", help="NAS directory holding <job>-{console.log,controller.tar.zst,guest.tar.zst}")
    r = sub.add_parser("reproduce")
    r.add_argument("target")
    r.add_argument("build_id")
    r.add_argument("--archive", action="store_true", help="also archive the reproduction")
    v = sub.add_parser("verify")
    v.add_argument("target")
    v.add_argument("build_id")
    e = sub.add_parser("env")
    e.add_argument("action", choices=["build", "show"])
    e.add_argument("env")
    cs = sub.add_parser("cas")
    cs.add_argument("action", choices=["register", "add", "add-tree", "add-git", "list"])
    cs.add_argument("--dir")
    cs.add_argument("--id")
    cs.add_argument("--sha256")
    cs.add_argument("--size", type=int)
    cs.add_argument("--kind")
    cs.add_argument("--desc")
    cs.add_argument("--origin")
    cs.add_argument("--nas-path")
    cs.add_argument("--format", default="none", choices=core.CATALOGUE_FORMATS)
    cs.add_argument("--private", action="store_true")
    cs.add_argument("--file")
    lk = sub.add_parser("device-lock")
    lk.add_argument("action", choices=["acquire", "release", "status"])
    lk.add_argument("device")
    lk.add_argument("--owner", default=os.environ.get("SCBUILD_AGENT", os.environ.get("USER", "?")))
    lk.add_argument("--purpose", default="")
    lk.add_argument("--force", action="store_true")
    co = sub.add_parser("controller")
    co.add_argument("action", choices=["show", "claim"])
    co.add_argument("--confirm", action="store_true")
    co.add_argument("--by", default=os.environ.get("SCBUILD_AGENT", os.environ.get("USER", "?")))
    rr = sub.add_parser("_run")
    rr.add_argument("job")
    rr.add_argument("--no-wait", action="store_true")
    return ap


COMMANDS = {"status": cmd_status, "targets": cmd_targets, "doctor": cmd_doctor, "prepare": cmd_prepare,
            "build": cmd_build, "jobs": cmd_jobs, "logs": cmd_logs, "cancel": cmd_cancel,
            "archive": cmd_archive, "clean": cmd_clean, "pin": cmd_pin, "reproduce": cmd_reproduce, "verify": cmd_verify,
            "env": cmd_env, "cas": cmd_cas, "device-lock": cmd_lock, "controller": cmd_controller}


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        ctx = Ctx()
        if core.is_mutating(a.cmd, getattr(a, "action", None)) and not (a.cmd == "controller"
                                                                          and a.action == "show"):
            if not (a.cmd == "controller" and core.controller_authority(ctx.cfg) is None):
                core.check_authority(ctx.cfg)
        if a.cmd == "_run":
            return run_job(ctx, a.job, foreground=False, wait=not a.no_wait)
        return COMMANDS[a.cmd](ctx, a) or 0
    except ScbuildError as e:
        print("scbuild: %s" % e, file=sys.stderr)
        return 2
