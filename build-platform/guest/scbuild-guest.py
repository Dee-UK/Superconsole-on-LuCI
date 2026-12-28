#!/usr/bin/env python3
"""scbuild guest agent: runs inside the unified build VM (not inside a sandbox).

The Mac-side controller copies this file into the VM and calls it through
`limactl shell`. It never receives NAS credentials. Explicit private build inputs
are owner-readable only in the CAS and staged workspace (including signing jobs).

Commands (all print JSON on stdout unless noted):
  facts                         host facts: memory, disk, cpu, load, jobs
  cas-has <sha256>              is the object present and verified
  cas-put <sha256> [private]    read object from stdin, verify, commit atomically
  env-install <env> <sha256>    unpack a worker root tarball from the CAS
  env-build-alpine <env> <sha256-of-apkset-tar>
                                build an Alpine worker root from an APK set
  run <jobdir>                  run a job (streams the build log on stdout)
  kill <jobdir>                 terminate a job's process group
  tar-out <jobdir> <subdir>     stream a job sub-directory as tar on stdout
  rm-job <jobdir>               delete a job workspace (controller decides)
"""
import fcntl
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

BUILD = Path(os.environ.get("SCBUILD_GUEST_ROOT", "/build"))
CAS = BUILD / "cache" / "cas"
TOOLCHAINS = BUILD / "toolchains"
JOBS = BUILD / "jobs"


def out(obj):
    sys.stdout.write(json.dumps(obj, sort_keys=True) + "\n")
    sys.stdout.flush()


def sha256_file(path, bufsize=4 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(bufsize)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def meminfo():
    vals = {}
    with open("/proc/meminfo") as f:
        for line in f:
            k, v = line.split(":", 1)
            vals[k] = int(v.split()[0]) * 1024
    return vals


def cpu_times():
    with open("/proc/stat") as f:
        parts = f.readline().split()[1:]
    nums = [int(x) for x in parts]
    idle = nums[3] + nums[4]
    return sum(nums), idle


def facts():
    mi = meminfo()
    st = os.statvfs(BUILD)
    running = []
    if JOBS.exists():
        for d in sorted(JOBS.iterdir()):
            pidf = d / "guest.pgid"
            if pidf.exists():
                try:
                    pg = int(pidf.read_text())
                    os.killpg(pg, 0)
                    running.append(d.name)
                except (ValueError, ProcessLookupError, PermissionError):
                    pass
    return {
        "mem_total": mi["MemTotal"],
        "mem_available": mi["MemAvailable"],
        "disk_free": st.f_bavail * st.f_frsize,
        "disk_total": st.f_blocks * st.f_frsize,
        "cpus": os.cpu_count(),
        "load": os.getloadavg(),
        "running_jobs": running,
        "bwrap": shutil.which("bwrap") is not None,
        "toolchains": sorted(p.name for p in TOOLCHAINS.iterdir() if (p / "READY").exists())
        if TOOLCHAINS.exists() else [],
    }


def cas_path(sha):
    if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
        raise SystemExit("invalid sha256: %r" % sha)
    return CAS / sha[:2] / sha


def cas_has(sha):
    p = cas_path(sha)
    ok = p.exists() and (p.parent / (sha + ".verified")).exists()
    return {"sha256": sha, "present": ok, "size": p.stat().st_size if ok else None}


def cas_put(sha, private=False):
    p = cas_path(sha)
    p.parent.mkdir(parents=True, exist_ok=True)
    lock = open(p.parent / (sha + ".lock"), "w")
    fcntl.flock(lock, fcntl.LOCK_EX)  # concurrent stagers of one object serialise
    try:
        if cas_has(sha)["present"]:
            if private:
                p.chmod(0o400)
            sys.stdin.buffer.read()  # drain, someone else committed it
            return {"sha256": sha, "committed": False, "already": True}
        tmp = p.parent / (sha + ".partial.%d" % os.getpid())
        h = hashlib.sha256()
        n = 0
        opener = (lambda path, flags: os.open(path, flags, 0o600)) if private else None
        with open(tmp, "wb", opener=opener) as f:
            while True:
                b = sys.stdin.buffer.read(4 << 20)
                if not b:
                    break
                h.update(b)
                f.write(b)
                n += len(b)
            f.flush()
            os.fsync(f.fileno())
        if h.hexdigest() != sha:
            tmp.unlink()
            raise SystemExit("cas-put: hash mismatch: got %s want %s" % (h.hexdigest(), sha))
        os.chmod(tmp, 0o400 if private else 0o444)
        os.rename(tmp, p)
        (p.parent / (sha + ".verified")).write_text(time.strftime("%Y-%m-%dT%H:%M:%SZ\n", time.gmtime()))
        return {"sha256": sha, "committed": True, "size": n}
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()


def _env_lock(env):
    TOOLCHAINS.mkdir(parents=True, exist_ok=True)
    lock = open(TOOLCHAINS / (env + ".lock"), "w")
    fcntl.flock(lock, fcntl.LOCK_EX)
    return lock


def env_install(env, sha):
    lock = _env_lock(env)
    d = TOOLCHAINS / env
    ready = d / "READY"
    if ready.exists() and json.loads(ready.read_text()).get("tar_sha256") == sha:
        return {"env": env, "installed": False, "already": True}
    src = cas_path(sha)
    if not cas_has(sha)["present"]:
        raise SystemExit("env-install: %s not staged" % sha)
    stage = TOOLCHAINS / (env + ".staging")
    shutil.rmtree(stage, ignore_errors=True)
    (stage / "root").mkdir(parents=True)
    subprocess.run(["tar", "--zstd", "-xpf", str(src), "-C", str(stage / "root"), "--no-same-owner"], check=True)
    (stage / "READY").write_text(json.dumps({"tar_sha256": sha, "installed": time.time()}))
    if d.exists():
        shutil.rmtree(d)
    os.rename(stage, d)
    lock.close()
    return {"env": env, "installed": True}


def env_build_alpine(env, apkset_sha):
    """Build a worker root from an Alpine APK set tarball, offline.

    The set must contain apk-tools-static and alpine-keys. Signatures are
    verified by apk against the keys from the alpine-keys package in the set.
    Produces a deterministic tar.zst and prints its sha256; the controller
    then stores it in the CAS.
    """
    lock = _env_lock(env)
    work = BUILD / "scratch" / ("envbuild-" + env)
    shutil.rmtree(work, ignore_errors=True)
    (work / "apks").mkdir(parents=True)
    subprocess.run(["tar", "-xf", str(cas_path(apkset_sha)), "-C", str(work / "apks")], check=True)
    apks = sorted((work / "apks").rglob("*.apk"))

    def unpack(prefix, dest):
        cand = [p for p in apks if p.name.startswith(prefix)]
        if len(cand) != 1:
            raise SystemExit("expected one %s package, found %d" % (prefix, len(cand)))
        dest.mkdir(parents=True, exist_ok=True)
        subprocess.run(["tar", "-xzf", str(cand[0]), "-C", str(dest)], check=True,
                       stderr=subprocess.DEVNULL)

    unpack("apk-tools-static-", work / "apkstatic")
    unpack("alpine-keys-", work / "keys")
    apk = work / "apkstatic" / "sbin" / "apk.static"
    keys = work / "keys" / "usr" / "share" / "apk" / "keys" / "aarch64"
    if not keys.exists():
        keys = work / "keys" / "etc" / "apk" / "keys"
    root = work / "root"
    root.mkdir()
    # Install exactly the files in the set (no repositories, no network).
    # --usermode: unprivileged install, no chown to root required.
    cmd = [str(apk), "--root", str(root), "--initdb", "--arch", "aarch64",
           "--keys-dir", str(keys), "--no-network", "--no-cache", "--usermode",
           "--no-scripts", "add"] + [str(p) for p in apks]
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (work / "apk-install.log").write_text(r.stdout)
    if r.returncode != 0:
        sys.stderr.write(r.stdout[-4000:])
        raise SystemExit("apk install failed")
    # busybox links are normally made by a trigger; create them explicitly.
    bb = root / "bin" / "busybox"
    if bb.exists():
        subprocess.run(["bwrap", "--bind", str(root), "/", "--dev", "/dev", "--proc", "/proc",
                        "/bin/busybox", "--install", "-s"], check=False)
    listing = subprocess.run(["bwrap", "--ro-bind", str(root), "/", "--dev", "/dev", "--proc", "/proc",
                              "/sbin/apk.static", "info"], stdout=subprocess.PIPE,
                             text=True, check=True)
    # Read exact package names and versions from the installed APK database.
    pkgs = []
    database = root / "lib/apk/db/installed"
    for record in database.read_text().split("\n\n"):
        fields = {}
        for line in record.splitlines():
            if len(line) > 2 and line[1] == ":":
                fields[line[0]] = line[2:]
        if "P" in fields and "V" in fields:
            pkgs.append(fields["P"] + "-" + fields["V"])
    pkgs.sort()
    if not pkgs:
        raise SystemExit("empty installed package inventory")
    # Installation logs contain timestamps and are not build inputs.
    (root / "var/log/apk.log").unlink(missing_ok=True)
    (work / "packages.lock").write_text("\n".join(pkgs) + "\n")
    # Pre-create mount points for read-only worker roots.
    for mountpoint in (
        "work",
        "scbuild",
        "scbuild/artifacts",
        "er701/build-wifi-20261108-v1",
    ):
        (root / mountpoint).mkdir(parents=True, exist_ok=True)

    (root / "scbuild/recipe.sh").touch()

    tarball = work / (env + ".tar.zst")
    subprocess.run(["tar", "--sort=name", "--mtime=@0", "--owner=0", "--group=0", "--numeric-owner",
                    "--pax-option=exthdr.name=%d/PaxHeaders/%f,delete=atime,delete=ctime",
                    "--zstd", "-cf", str(tarball), "-C", str(root), "."], check=True)
    sha = sha256_file(tarball)
    lock.close()
    return {"env": env, "tarball": str(tarball), "sha256": sha, "size": tarball.stat().st_size,
            "packages": pkgs, "packages_lock": str(work / "packages.lock")}


def env_build_debian(env, spec_json):
    """Build a Debian worker root with mmdebstrap from a pinned snapshot.debian.org mirror.

    apt verifies the Release signatures with the given keyring; every package is the
    version published at the snapshot timestamp. Runs mmdebstrap as root inside the VM
    (unprivileged user namespaces are reserved for bwrap); the jobs that use the root
    stay unprivileged. Produces a deterministic tar.zst and the dpkg inventory.
    """
    spec = json.loads(spec_json)
    lock = _env_lock(env)
    work = BUILD / "scratch" / ("envbuild-" + env)
    subprocess.run(["sudo", "rm", "-rf", str(work)], check=True)
    work.mkdir(parents=True)
    root = work / "root"
    epoch = str(__import__("calendar").timegm(time.strptime(spec["snapshot"], "%Y%m%dT%H%M%SZ")))
    cmd = ["sudo", "env", "SOURCE_DATE_EPOCH=" + epoch, "mmdebstrap", "--mode=root", "--variant=minbase",
           "--architectures=arm64", "--keyring=" + spec["keyring"],
           "--aptopt=Acquire::Check-Valid-Until \"false\"",
           "--include=" + ",".join(spec["packages"]), spec["suite"], str(root), spec["mirror"]]
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    (work / "mmdebstrap.log").write_text(r.stdout)
    if r.returncode != 0:
        sys.stderr.write(r.stdout[-4000:])
        raise SystemExit("mmdebstrap failed")
    q = subprocess.run(["sudo", "chroot", str(root), "dpkg-query", "-W", "-f", "${Package}=${Version} ${Architecture}\n"],
                       stdout=subprocess.PIPE, text=True, check=True)
    pkgs = sorted(x for x in q.stdout.splitlines() if x)
    if not pkgs:
        raise SystemExit("empty installed package inventory")
    (work / "packages.lock").write_text("\n".join(pkgs) + "\n")
    # Non-reproducible caches and logs are not part of the environment.
    subprocess.run(["sudo", "sh", "-c", "rm -rf %s/var/cache/apt/* %s/var/lib/apt/lists/* %s/var/log/* "
                    "%s/etc/machine-id; mkdir -p %s/work %s/scbuild/artifacts && touch %s/scbuild/recipe.sh; "
                    "rm -f %s/etc/resolv.conf; : > %s/etc/resolv.conf"
                    % ((shlex_quote(str(root)),) * 9)], check=True)
    tarball = work / (env + ".tar.zst")
    # Device nodes cannot be recreated by unprivileged extraction; bwrap supplies /dev.
    subprocess.run(["sudo", "tar", "--sort=name", "--mtime=@" + epoch, "--owner=0", "--group=0", "--numeric-owner",
                    "--pax-option=exthdr.name=%d/PaxHeaders/%f,delete=atime,delete=ctime",
                    "--exclude=./dev/*", "--zstd", "-cf", str(tarball), "-C", str(root), "."], check=True)
    subprocess.run(["sudo", "chown", "%d:%d" % (os.getuid(), os.getgid()), str(tarball)], check=True)
    subprocess.run(["sudo", "rm", "-rf", str(root)], check=True)
    sha = sha256_file(tarball)
    lock.close()
    return {"env": env, "tarball": str(tarball), "sha256": sha, "size": tarball.stat().st_size,
            "packages": pkgs, "packages_lock": str(work / "packages.lock")}


def shlex_quote(s):
    import shlex
    return shlex.quote(s)

class Sampler(threading.Thread):
    def __init__(self, path, interval=5.0):
        super().__init__(daemon=True)
        self.path = path
        self.interval = interval
        self.stop = threading.Event()
        self.peak_used = 0
        self.min_avail = None
        self.peak_disk_used = 0
        st = os.statvfs(BUILD)
        self.start_disk_used = (st.f_blocks - st.f_bfree) * st.f_frsize
        self.cpu_samples = []

    def run(self):
        last = cpu_times()
        with open(self.path, "a") as f:
            while not self.stop.wait(self.interval):
                mi = meminfo()
                used = mi["MemTotal"] - mi["MemAvailable"]
                st = os.statvfs(BUILD)
                disk_used = (st.f_blocks - st.f_bfree) * st.f_frsize
                tot, idle = cpu_times()
                dt, di = tot - last[0], idle - last[1]
                last = (tot, idle)
                busy = 0.0 if dt <= 0 else 100.0 * (dt - di) / dt
                self.peak_used = max(self.peak_used, used)
                self.min_avail = mi["MemAvailable"] if self.min_avail is None else min(self.min_avail, mi["MemAvailable"])
                self.peak_disk_used = max(self.peak_disk_used, disk_used)
                self.cpu_samples.append(busy)
                f.write(json.dumps({"t": time.time(), "mem_used": used, "mem_available": mi["MemAvailable"],
                                    "disk_used": disk_used, "cpu_busy_pct": round(busy, 1),
                                    "load1": os.getloadavg()[0]}) + "\n")
                f.flush()


def dir_size(path):
    total = 0
    for root, dirs, files in os.walk(path):
        for n in files:
            try:
                total += os.lstat(os.path.join(root, n)).st_blocks * 512
            except FileNotFoundError:
                pass
    return total


def check_expectations(jobdir, spec):
    """Compare artifacts with the profile's expectations.

    Groups: 'abi' (configuration / exported symbols), 'binary' (bit identity),
    'info' (reported, never fatal). Returns a verification record.
    """
    art = jobdir / "artifacts"
    checks = []
    for group, items in sorted(spec.get("sha256", {}).items()):
        for name, want in sorted(items.items()):
            p = art / name
            got = sha256_file(p) if p.exists() else None
            checks.append({"group": group, "kind": "sha256", "file": name, "expected": want,
                           "actual": got, "pass": got == want})
    for group, items in sorted(spec.get("text", {}).items()):
        for name, want in sorted(items.items()):
            p = art / name
            got = p.read_text().strip() if p.exists() else None
            checks.append({"group": group, "kind": "text", "file": name, "expected": want,
                           "actual": got, "pass": got == want})
    groups = {}
    for c in checks:
        groups.setdefault(c["group"], []).append(c["pass"])
    summary = {g: all(v) for g, v in groups.items()}
    return {"checks": checks, "groups": summary,
            "required_pass": all(summary.get(g, True) for g in spec.get("required", ["abi"]))}


def run_job(jobdir):
    jobdir = Path(jobdir)
    job = json.loads((jobdir / "job.json").read_text())
    os.setpgrp() if os.getpgrp() != os.getpid() else None
    marker = jobdir / "guest.pgid"
    marker.write_text(str(os.getpgrp()))
    try:
        return run_sandbox(jobdir, job)
    finally:
        # Setup can exit before the sandbox produces a result.
        marker.unlink(missing_ok=True)


def run_sandbox(jobdir, job):
    work = jobdir / "work"
    art = jobdir / "artifacts"
    work.mkdir(exist_ok=True)
    art.mkdir(exist_ok=True)
    t0 = time.time()
    log = sys.stdout

    def say(msg):
        log.write("[scbuild-guest %s] %s\n" % (time.strftime("%H:%M:%S"), msg))
        log.flush()

    root = TOOLCHAINS / job["env"] / "root"
    ready = TOOLCHAINS / job["env"] / "READY"
    if not ready.exists() or json.loads(ready.read_text()).get("tar_sha256") != job["env_sha256"]:
        say("toolchain %s not installed at %s" % (job["env"], job["env_sha256"]))
        return 70
    for inp in job.get("inputs", []):
        src = cas_path(inp["sha256"])
        if not cas_has(inp["sha256"])["present"]:
            say("input %s missing from cache" % inp["id"])
            return 71
        if inp.get("verify_on_use", True):
            got = sha256_file(src)
            if got != inp["sha256"]:
                say("input %s corrupt in cache: %s" % (inp["id"], got))
                return 72
        dest = work / inp.get("dest", inp["id"])
        dest.mkdir(parents=True, exist_ok=True, mode=0o700 if inp.get("private") else 0o755)
        if inp.get("private"):
            dest.chmod(0o700)
        unpack = inp.get("unpack", "none")
        say("unpacking %s (%s) -> %s" % (inp["id"], unpack, dest.relative_to(jobdir)))
        if unpack == "none":
            output = dest / inp.get("name", inp["id"])
            shutil.copyfile(src, output)
            if inp.get("private"):
                output.chmod(0o600)
        else:
            flag = {"tar": "-xf", "tar.gz": "-xzf", "tar.zst": "--zstd -xf", "tar.xz": "-xJf"}[unpack]
            cmd = ["tar"] + flag.split() + [str(src), "-C", str(dest), "--no-same-owner",
                                            "--no-same-permissions"]
            if inp.get("strip"):
                cmd.append("--strip-components=%d" % inp["strip"])
            for m in inp.get("members", []):
                cmd.append(m)
            subprocess.run(cmd, check=True)
    t_staged = time.time()

    b = ["bwrap", "--ro-bind", str(root), "/", "--dev", "/dev", "--proc", "/proc",
         "--tmpfs", "/tmp"] + ([] if job.get("network") else ["--unshare-net"]) + [
         "--unshare-pid", "--unshare-ipc", "--unshare-uts",
         "--hostname", job.get("hostname", "scbuild"), "--die-with-parent", "--new-session",
         "--clearenv"]
    if job.get("network"):
        # Fetch jobs only: resolve names through the VM's resolver.
        b += ["--ro-bind", "/etc/resolv.conf", "/etc/resolv.conf"]
        say("network: enabled for this fetch job")
    for bind in job.get("binds", []):
        hostp = jobdir / bind["src"]
        hostp.mkdir(parents=True, exist_ok=True)
        b += ["--bind", str(hostp), bind["dst"]]
    b += ["--ro-bind", str(jobdir / "recipe.sh"), "/scbuild/recipe.sh",
          "--bind", str(art), "/scbuild/artifacts",
          "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
          "--setenv", "HOME", "/tmp", "--setenv", "LANG", "C", "--setenv", "LC_ALL", "C",
          "--setenv", "SCBUILD_JOBS", str(job["make_jobs"]),
          "--setenv", "SCBUILD_ARTIFACTS", "/scbuild/artifacts",
          "--setenv", "SCBUILD_JOB_ID", job["id"]]
    for k, v in sorted(job.get("env_vars", {}).items()):
        b += ["--setenv", k, str(v)]
    b += ["/bin/bash", "/scbuild/recipe.sh"]
    (jobdir / "sandbox-command.json").write_text(json.dumps(b, indent=1))
    say("sandbox start: env=%s jobs=%s" % (job["env"], job["make_jobs"]))
    sampler = Sampler(jobdir / "metrics.jsonl")
    sampler.start()
    proc = subprocess.Popen(b, stdout=sys.stdout, stderr=subprocess.STDOUT)
    (jobdir / "sandbox.pid").write_text(str(proc.pid))

    def on_term(signum, frame):
        say("received signal %d, stopping sandbox" % signum)
        try:
            proc.terminate()
        except ProcessLookupError:
            pass
    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGHUP, on_term)
    rc = proc.wait()
    sampler.stop.set()
    sampler.join(10)
    t_built = time.time()
    ru = __import__("resource").getrusage(__import__("resource").RUSAGE_CHILDREN)
    verification = None
    if rc == 0:
        sums = []
        for p in sorted(art.rglob("*")):
            if p.is_file() and p.name != "SHA256SUMS":
                sums.append("%s  %s" % (sha256_file(p), p.relative_to(art)))
        (art / "SHA256SUMS").write_text("\n".join(sums) + "\n")
        if job.get("expect"):
            verification = check_expectations(jobdir, job["expect"])
            (jobdir / "verification.json").write_text(json.dumps(verification, indent=1, sort_keys=True))
    cpu = sampler.cpu_samples
    result = {
        "exit_code": rc, "started": t0, "staged": t_staged, "finished": t_built,
        "build_seconds": round(t_built - t_staged, 1), "stage_seconds": round(t_staged - t0, 1),
        "peak_guest_mem_used": sampler.peak_used, "min_guest_mem_available": sampler.min_avail,
        "peak_guest_disk_used": sampler.peak_disk_used,
        "start_guest_disk_used": sampler.start_disk_used,
        "workspace_bytes": dir_size(jobdir),
        "cpu_busy_avg_pct": round(sum(cpu) / len(cpu), 1) if cpu else None,
        "cpu_busy_max_pct": max(cpu) if cpu else None,
        "children_user_s": round(ru.ru_utime, 1), "children_sys_s": round(ru.ru_stime, 1),
        "children_maxrss_kb": ru.ru_maxrss,
        "verification": verification,
    }
    (jobdir / "result.json").write_text(json.dumps(result, indent=1, sort_keys=True))
    say("sandbox exit %d after %.0fs" % (rc, t_built - t_staged))
    if verification is not None:
        for c in verification["checks"]:
            say("verify %-6s %-28s %s" % (c["group"], c["file"], "PASS" if c["pass"] else "DIFF"))
    return rc


def kill_job(jobdir):
    jobdir = Path(jobdir)
    pidf = jobdir / "guest.pgid"
    if not pidf.exists():
        return {"killed": False, "reason": "no running process group"}
    pg = int(pidf.read_text())
    try:
        os.killpg(pg, signal.SIGTERM)
    except ProcessLookupError:
        pidf.unlink(missing_ok=True)
        return {"killed": False, "reason": "already gone"}
    for _ in range(40):
        time.sleep(0.25)
        try:
            os.killpg(pg, 0)
        except ProcessLookupError:
            pidf.unlink(missing_ok=True)
            return {"killed": True, "signal": "TERM"}
    os.killpg(pg, signal.SIGKILL)
    pidf.unlink(missing_ok=True)
    return {"killed": True, "signal": "KILL"}


def safe_jobdir(arg):
    p = Path(arg).resolve()
    if p.parent != JOBS.resolve():
        raise SystemExit("refusing path outside %s: %s" % (JOBS, p))
    return p


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, args = argv[0], argv[1:]
    if cmd == "facts":
        out(facts())
    elif cmd == "cas-has":
        out(cas_has(args[0]))
    elif cmd == "cas-put":
        out(cas_put(args[0], private=len(args) == 2 and args[1] == "private"))
    elif cmd == "env-install":
        out(env_install(args[0], args[1]))
    elif cmd == "env-build-alpine":
        out(env_build_alpine(args[0], args[1]))
    elif cmd == "env-build-debian":
        out(env_build_debian(args[0], sys.stdin.read()))
    elif cmd == "run":
        return run_job(safe_jobdir(args[0]))
    elif cmd == "kill":
        out(kill_job(safe_jobdir(args[0])))
    elif cmd == "tar-out":
        jd = safe_jobdir(args[0])
        sub = args[1]
        if "/" in sub or sub.startswith("."):
            raise SystemExit("bad subdir")
        os.execvp("tar", ["tar", "-cf", "-", "-C", str(jd), sub])
    elif cmd == "rm-job":
        jd = safe_jobdir(args[0])
        if (jd / "guest.pgid").exists():
            raise SystemExit("job still running")
        shutil.rmtree(jd)
        out({"removed": str(jd)})
    else:
        raise SystemExit("unknown command " + cmd)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
