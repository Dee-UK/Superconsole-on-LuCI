"""Configuration, profiles, catalogue and on-disk state for scbuild.

Everything here is pure Python (stdlib only) so it can be unit-tested
without a VM, NAS or devices.
"""
import hashlib
import json
import os
import re
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

PLATFORM_DIR = Path(__file__).resolve().parent.parent          # build-platform
REPO_ROOT = PLATFORM_DIR.parent                                 # repository root
PROFILES_DIR = REPO_ROOT / "devices"                            # devices/<id>/<id>.toml
COMPONENTS_DIR = REPO_ROOT / "product" / "superconsole" / "packages"  # <id>/<id>.toml with [component]
DISTRIBUTION_DIR = REPO_ROOT / "distribution" / "openwrt"                # <id>/<id>.toml with [component]
CATALOGUE_PATH = PLATFORM_DIR / "catalogue.json"
ENVIRONMENTS_DIR = PLATFORM_DIR / "environments"
RECIPES_DIR = PLATFORM_DIR / "recipes"
GUEST_AGENT = PLATFORM_DIR / "guest" / "scbuild-guest.py"

SHA_RE = re.compile(r"^[0-9a-f]{64}$")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,80}$")


class ScbuildError(Exception):
    """An operator-facing refusal or failure (printed without a traceback)."""


@dataclass
class Config:
    home: Path
    lima_home: Path
    instance: str = "scbuild"
    nas_host: str = "sc-archive"
    nas_root: str = "/srv/superconsole"
    max_native_jobs: int = 2
    max_mac_qemu_jobs: int = 1
    host_min_free_gb: float = 40.0
    host_min_memory_level: int = 15       # kern.memorystatus_level (% free)
    guest_reserve_gb: float = 5.0
    guest_mem_reserve_mb: int = 512

    @property
    def control(self):
        return self.home / "control"

    @property
    def jobs_dir(self):
        return self.control / "jobs"

    @property
    def locks_dir(self):
        return self.control / "locks"

    @property
    def receipts_dir(self):
        return self.control / "receipts"

    @property
    def logs_dir(self):
        return self.home / "logs"

    @property
    def mac_scratch(self):
        return self.home / "scratch"

    @classmethod
    def load(cls, env=None):
        env = os.environ if env is None else env
        home = Path(env.get("SCBUILD_HOME", str(Path.home() / "SuperConsole"))).expanduser()
        cfg = cls(home=home, lima_home=Path(env.get("SCBUILD_LIMA_HOME", str(home / "lima"))))
        path = home / "control" / "config.toml"
        if path.exists():
            data = tomllib.loads(path.read_text())
            for k, v in data.items():
                if not hasattr(cfg, k):
                    raise ScbuildError("unknown setting %r in %s" % (k, path))
                setattr(cfg, k, Path(v).expanduser() if k in ("home", "lima_home") else v)
        for k in ("nas_host", "nas_root", "instance"):
            if env.get("SCBUILD_" + k.upper()):
                setattr(cfg, k, env["SCBUILD_" + k.upper()])
        for k in ("max_native_jobs", "max_mac_qemu_jobs"):
            if env.get("SCBUILD_" + k.upper()):
                setattr(cfg, k, int(env["SCBUILD_" + k.upper()]))
        return cfg

    def ensure_dirs(self):
        for d in (self.control, self.jobs_dir, self.locks_dir, self.receipts_dir, self.logs_dir,
                  self.mac_scratch):
            d.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------- catalogue

CATALOGUE_FORMATS = ("none", "tar", "tar.gz", "tar.zst", "tar.xz")

@dataclass
class CatalogueEntry:
    id: str
    sha256: str
    size: int
    kind: str
    description: str
    origin: str = ""
    nas_path: str = ""          # relative to Config.nas_root; default cas/sha256/xx/<sha>
    format: str = "none"        # none | tar | tar.gz | tar.zst | tar.xz
    private: bool = False
    notes: str = ""

    @property
    def cas_rel(self):
        return "cas/sha256/%s/%s" % (self.sha256[:2], self.sha256)

    @property
    def location(self):
        return self.nas_path or self.cas_rel


def validate_catalogue_entry(e):
    """Use the same entry contract before persistence and when reading it."""
    if not ID_RE.match(e.id):
        raise ScbuildError("bad catalogue id %r" % e.id)
    if not SHA_RE.match(e.sha256):
        raise ScbuildError("bad sha256 for %s" % e.id)
    if e.format not in CATALOGUE_FORMATS:
        raise ScbuildError("bad format for %s" % e.id)
    if e.nas_path and (e.nas_path.startswith("/") or ".." in e.nas_path.split("/")):
        raise ScbuildError("nas_path must be relative for %s" % e.id)


def load_catalogue(path=CATALOGUE_PATH):
    data = json.loads(Path(path).read_text())
    if data.get("schema") != 1:
        raise ScbuildError("catalogue schema must be 1")
    entries = {}
    for raw in data["entries"]:
        e = CatalogueEntry(**raw)
        validate_catalogue_entry(e)
        if e.id in entries:
            raise ScbuildError("duplicate catalogue id %s" % e.id)
        entries[e.id] = e
    return entries


def add_catalogue_entry(entry, path=CATALOGUE_PATH):
    validate_catalogue_entry(entry)
    data = json.loads(Path(path).read_text()) if Path(path).exists() else {"schema": 1, "entries": []}
    data["entries"] = [x for x in data["entries"] if x["id"] != entry.id]
    data["entries"].append({k: getattr(entry, k) for k in CatalogueEntry.__dataclass_fields__})
    data["entries"].sort(key=lambda x: x["id"])
    Path(path).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


# ---------------------------------------------------------------- profiles

RUNNERS = ("native-vm", "mac-qemu")
ARTIFACT_GROUPS = ("abi", "binary", "info")


@dataclass
class BuildSpec:
    target: str
    kind: str
    runner: str
    recipe: str
    env: str = ""
    inputs: list = field(default_factory=list)
    binds: list = field(default_factory=list)
    env_vars: dict = field(default_factory=dict)
    hostname: str = "scbuild"
    artifacts: list = field(default_factory=list)
    expect: dict = field(default_factory=dict)
    resources: dict = field(default_factory=dict)
    exclusive: list = field(default_factory=list)   # extra lock names
    network: bool = False                           # only 'fetch' builds may use the network
    notes: str = ""

    @property
    def disk_gb(self):
        return float(self.resources.get("disk_gb", 10))

    @property
    def mem_mb(self):
        return int(self.resources.get("mem_mb", 1500))

    @property
    def max_jobs(self):
        return int(self.resources.get("max_jobs", 6))


@dataclass
class Profile:
    id: str
    path: Path
    data: dict
    builds: dict
    source_text: str | None = None

    @property
    def kind(self):
        return "component" if "component" in self.data else "device"

    @property
    def aliases(self):
        return [self.id] + list(self.data[self.kind].get("aliases", []))

    def build(self, kind):
        if kind not in self.builds:
            raise ScbuildError("%s has no %r build; available: %s" % (self.id, kind, ", ".join(sorted(self.builds))))
        return self.builds[kind]

    @property
    def digest(self):
        return hashlib.sha256(self.source_text.encode() if self.source_text is not None
                              else self.path.read_bytes()).hexdigest()


REQUIRED_SECTIONS = ("device", "kernel", "openwrt", "acceleration", "firmware", "signing",
                     "qualification", "deployment")


def load_profile(path, catalogue=None, environments=None, *, text=None, recipe_exists=None):
    path = Path(path)
    data = tomllib.loads(path.read_text() if text is None else text)
    if data.get("schema") != 1:
        raise ScbuildError("%s: schema must be 1" % path.name)
    if "component" in data:
        # A product component (e.g. an APK): no device, kernel or firmware sections.
        for s in ("component", "deployment"):
            if s not in data:
                raise ScbuildError("%s: missing [%s]" % (path.name, s))
        dev = data["component"]
        for k in ("id", "name", "arch"):
            if k not in dev:
                raise ScbuildError("%s: component.%s missing" % (path.name, k))
    else:
        for s in REQUIRED_SECTIONS:
            if s not in data:
                raise ScbuildError("%s: missing [%s]" % (path.name, s))
        dev = data["device"]
        for k in ("id", "name", "soc", "soc_family", "arch"):
            if k not in dev:
                raise ScbuildError("%s: device.%s missing" % (path.name, k))
    if path.stem != dev["id"]:
        raise ScbuildError("%s: file name must equal device.id %r" % (path.name, dev["id"]))
    if data["deployment"].get("authorised") is not False:
        raise ScbuildError("%s: deployment.authorised must be false (scbuild never deploys)" % path.name)
    builds = {}
    for kind, b in data.get("build", {}).items():
        spec = BuildSpec(target=dev["id"], kind=kind, **b)
        if spec.runner not in RUNNERS:
            raise ScbuildError("%s: build.%s.runner %r" % (path.name, kind, spec.runner))
        if spec.network and kind != "fetch":
            raise ScbuildError("%s: build.%s may not use the network; only 'fetch' builds can" % (path.name, kind))
        if spec.runner == "native-vm" and not spec.env:
            raise ScbuildError("%s: build.%s needs env" % (path.name, kind))
        if environments is not None and spec.env and spec.env not in environments:
            raise ScbuildError("%s: build.%s env %r not defined" % (path.name, kind, spec.env))
        recipe = REPO_ROOT / spec.recipe
        if not (recipe_exists(spec.recipe) if recipe_exists else recipe.is_file()):
            raise ScbuildError("%s: recipe %s not found" % (path.name, spec.recipe))
        for inp in spec.inputs:
            if catalogue is not None and inp["id"] not in catalogue:
                raise ScbuildError("%s: input %r not in catalogue" % (path.name, inp["id"]))
        for g in spec.expect.get("sha256", {}):
            if g not in ARTIFACT_GROUPS:
                raise ScbuildError("%s: expect group %r" % (path.name, g))
        for bnd in spec.binds:
            if not bnd["dst"].startswith("/") or ".." in bnd["src"].split("/") or bnd["src"].startswith("/"):
                raise ScbuildError("%s: bad bind %r" % (path.name, bnd))
        builds[kind] = spec
    return Profile(id=dev["id"], path=path, data=data, builds=builds, source_text=text)


def load_environments(dirpath=ENVIRONMENTS_DIR):
    envs = {}
    for d in sorted(Path(dirpath).iterdir()):
        f = d / "environment.toml"
        if f.is_file():
            data = tomllib.loads(f.read_text())
            if data.get("id") != d.name:
                raise ScbuildError("%s: id must equal directory name" % f)
            envs[d.name] = data
    return envs


def load_profiles(dirpath=PROFILES_DIR, catalogue=None, environments=None, components=COMPONENTS_DIR):
    profiles = {}
    files = sorted(Path(dirpath).glob("*/*.toml"))
    for extra in ([components, DISTRIBUTION_DIR] if components is not None else []):
        if Path(extra).is_dir():
            files += sorted(Path(extra).glob("*/*.toml"))
    for f in files:
        if f.stem != f.parent.name:
            continue                                            # only devices/<id>/<id>.toml is a build profile
        p = load_profile(f, catalogue, environments)
        if p.id in profiles:
            raise ScbuildError("duplicate profile id %s (%s)" % (p.id, f))
        profiles[p.id] = p
    return profiles


def resolve_target(profiles, name):
    name = name.lower()
    for p in profiles.values():
        if name in [a.lower() for a in p.aliases]:
            return p
    raise ScbuildError("unknown target %r; known: %s" % (name, ", ".join(sorted(profiles))))


# ---------------------------------------------------------------- scheduling

def make_jobs_for(spec, guest_cpus, active_native):
    """Compilation jobs for one worker given how many native builds run.

    One build alone uses all guest CPUs; with N concurrent builds each gets an
    equal share (at least 1), capped by the profile's max_jobs.
    """
    share = max(1, guest_cpus // max(1, active_native))
    return max(1, min(spec.max_jobs, share))


@dataclass
class HostFacts:
    free_gb: float
    memory_level: int          # % of RAM free per macOS
    nas_ok: bool


@dataclass
class GuestFacts:
    free_gb: float
    mem_available_mb: int
    mem_total_mb: int
    cpus: int
    running: list


def admission(cfg, spec, running_jobs, host, guest, need_nas):
    """Return (ok, reasons). running_jobs: list of job dicts with status running."""
    reasons = []
    same = [j for j in running_jobs if j["target"] == spec.target and j["kind"] == spec.kind]
    if same:
        reasons.append("conflict: %s %s already running as %s" % (spec.target, spec.kind, same[0]["id"]))
    locks = set(spec.exclusive)
    for j in running_jobs:
        if locks & set(j.get("exclusive", [])):
            reasons.append("conflict: lock %s held by %s" % (sorted(locks & set(j["exclusive"])), j["id"]))
    if spec.runner == "native-vm":
        n = len([j for j in running_jobs if j["runner"] == "native-vm"])
        if n >= cfg.max_native_jobs:
            reasons.append("capacity: %d native builds running (max %d)" % (n, cfg.max_native_jobs))
        if guest is None:
            reasons.append("guest: build VM not reachable")
        else:
            committed = sum(float(j.get("disk_gb", 0)) for j in running_jobs if j["runner"] == "native-vm")
            if guest.free_gb - committed < spec.disk_gb + cfg.guest_reserve_gb:
                reasons.append("guest disk: %.1f GB free, %.1f GB committed, need %.1f + %.1f reserve"
                               % (guest.free_gb, committed, spec.disk_gb, cfg.guest_reserve_gb))
            mem_committed = sum(int(j.get("mem_mb", 0)) for j in running_jobs if j["runner"] == "native-vm")
            # Budget against estimates as well as the live snapshot: a build that
            # has just started has not yet reached its peak.
            budget = min(guest.mem_available_mb, guest.mem_total_mb - mem_committed) - cfg.guest_mem_reserve_mb
            if budget < spec.mem_mb:
                reasons.append("guest memory: %d MB usable (%d available, %d committed), need %d"
                               % (budget, guest.mem_available_mb, mem_committed, spec.mem_mb))
    else:
        n = len([j for j in running_jobs if j["runner"] == "mac-qemu"])
        if n >= cfg.max_mac_qemu_jobs:
            reasons.append("capacity: %d mac-qemu jobs running (max %d)" % (n, cfg.max_mac_qemu_jobs))
    mac_committed = sum(float(j.get("disk_gb", 0)) for j in running_jobs if j["runner"] == "mac-qemu")
    need_host = cfg.host_min_free_gb + (spec.disk_gb if spec.runner == "mac-qemu" else 0) + mac_committed
    if host.free_gb < need_host:
        reasons.append("host disk: %.1f GB free, need %.1f" % (host.free_gb, need_host))
    if host.memory_level < cfg.host_min_memory_level:
        reasons.append("host memory: macOS reports %d%% free, need %d%%" % (host.memory_level, cfg.host_min_memory_level))
    if need_nas and not host.nas_ok:
        reasons.append("nas: unreachable and inputs are not cached")
    return (not reasons, reasons)


# ---------------------------------------------------------------- job state

STATES = ("queued", "staging", "running", "succeeded", "failed", "cancelled", "interrupted", "refused")
TERMINAL = ("succeeded", "failed", "cancelled", "interrupted", "refused")


def new_job_id(target, kind, now=None):
    now = time.gmtime(now)
    rnd = hashlib.sha256(os.urandom(16)).hexdigest()[:4]
    return "%s-%s-%s-%s" % (target, kind, time.strftime("%Y%m%dt%H%M%Sz", now), rnd)


class JobStore:
    def __init__(self, cfg):
        self.cfg = cfg

    def path(self, job_id):
        if not ID_RE.match(job_id):
            raise ScbuildError("bad job id %r" % job_id)
        return self.cfg.jobs_dir / job_id

    def create(self, job):
        d = self.path(job["id"])
        d.mkdir(parents=True)
        self.save(job)
        return d

    def save(self, job):
        d = self.path(job["id"])
        tmp = d / "job.json.tmp"
        tmp.write_text(json.dumps(job, indent=1, sort_keys=True))
        os.replace(tmp, d / "job.json")

    def load(self, job_id):
        p = self.path(job_id) / "job.json"
        if not p.exists():
            raise ScbuildError("no such job %s" % job_id)
        return json.loads(p.read_text())

    def all(self):
        if not self.cfg.jobs_dir.exists():
            return []
        jobs = []
        for d in sorted(self.cfg.jobs_dir.iterdir()):
            if (d / "job.json").exists():
                jobs.append(json.loads((d / "job.json").read_text()))
        return jobs

    def transition(self, job, state, **extra):
        if state not in STATES:
            raise ValueError(state)
        if job["status"] in TERMINAL and state != job["status"]:
            raise ScbuildError("job %s already %s" % (job["id"], job["status"]))
        job["status"] = state
        job.setdefault("history", []).append([time.time(), state])
        job.update(extra)
        self.save(job)
        return job


def pid_alive(pid):
    if not pid:
        return False
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def reconcile(store, job):
    """A job whose controller process vanished is 'interrupted', not 'running'."""
    if job["status"] in ("queued", "staging", "running") and not pid_alive(job.get("controller_pid")):
        store.transition(job, "interrupted", note="controller process %s vanished" % job.get("controller_pid"))
    return job


# ---------------------------------------------------------------- manifests

def sha256_path(path, bufsize=4 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(bufsize), b""):
            h.update(b)
    return h.hexdigest()


def parse_sha256sums(text):
    out = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        h, name = line.split(None, 1)
        out[name.strip().lstrip("*").removeprefix("./")] = h
    return out


FORBIDDEN_PATH_PATTERNS = [
    re.compile(r"work/mc7510-native-alpha2[0-2]"),
    re.compile(r"/private/tmp/"),
    re.compile(r"\.lima-y5/"),
    re.compile(r"\.e5-build-20261121/"),
]


def lint_no_mutable_paths(text):
    """Return offending substrings: releases must not depend on retired workspaces."""
    bad = []
    for pat in FORBIDDEN_PATH_PATTERNS:
        bad += [m.group(0) for m in pat.finditer(text)]
    return bad


# ------------------------------------------------------------------ hardening (product repo, 26 Nov 2026)

def success_evidence(result, artifact_sums):
    """Reasons a job must not be treated as a successful build. Empty list = evidence present.

    Shared by job completion and archive admission, so a job can never reach
    'succeeded' (and so never the archive) without real compilation evidence.
    """
    result = result or {}
    reasons = []
    if result.get("exit_code") != 0:
        reasons.append("guest exit code %r" % result.get("exit_code"))
    if not (result.get("build_seconds") or 0) > 0:
        reasons.append("no build time recorded")
    if not artifact_sums:
        reasons.append("no artifact checksums")
    ver = result.get("verification")
    if ver is not None and not ver.get("required_pass"):
        reasons.append("required verification groups failed")
    return reasons


MUTATING = {"prepare", "build", "cancel", "archive", "clean", "reproduce", "_run", "controller", "pin"}
MUTATING_ACTIONS = {"env": {"build"}, "cas": {"add", "add-tree", "add-git", "register"}, "device-lock": {"acquire", "release"}}


def is_mutating(cmd, action=None):
    return cmd in MUTATING or action in MUTATING_ACTIONS.get(cmd, set())


def controller_file(cfg):
    return cfg.control / "controller.json"


def controller_authority(cfg):
    f = controller_file(cfg)
    if not f.exists():
        return None
    return json.loads(f.read_text())


def check_authority(cfg, repo_root=None):
    """Refuse state-changing commands unless this repository is the recorded controller.

    Fail-closed: with no controller record, no controller may change state. The record is
    written by 'scbuild controller claim --confirm' at cut-over (ADR-0003).
    """
    repo_root = Path(repo_root or REPO_ROOT).resolve()
    rec = controller_authority(cfg)
    if rec is None:
        raise ScbuildError("no controller authority recorded in %s; state-changing commands are refused "
                           "until cut-over ('scbuild controller claim --confirm')" % controller_file(cfg))
    if Path(rec["repository_path"]).resolve() != repo_root:
        raise ScbuildError("this controller (%s) is not the authorised controller (%s, since %s); "
                           "read-only commands only" % (repo_root, rec["repository_path"], rec.get("since")))
    return rec


def controller_source_digest():
    """SHA-256 over the controller's own source, recorded in every job for provenance."""
    h = hashlib.sha256()
    for p in sorted(list((PLATFORM_DIR / "scbuild").glob("*.py")) + [PLATFORM_DIR / "scbuild.py", GUEST_AGENT]):
        h.update(p.relative_to(PLATFORM_DIR).as_posix().encode() + b"\0")
        h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()
