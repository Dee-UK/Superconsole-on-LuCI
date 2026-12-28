"""Side-effecting backends: the build VM, the NAS and the Mac host."""
import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path

from .core import GUEST_AGENT, GuestFacts, HostFacts, ScbuildError, sha256_path

GUEST_AGENT_PATH = "/build/manifests/scbuild-guest.py"


class Vm:
    def __init__(self, cfg):
        self.cfg = cfg
        self.env = dict(os.environ, LIMA_HOME=str(cfg.lima_home))

    def _base(self):
        return ["limactl", "--tty=false", "shell", "--workdir", "/", self.cfg.instance]

    def status(self):
        if not shutil.which("limactl"):
            return "limactl-missing"
        r = subprocess.run(["limactl", "list", "--format", "{{.Status}}", self.cfg.instance],
                           env=self.env, capture_output=True, text=True)
        return r.stdout.strip() or "absent"

    def sh(self, script, input=None, check=True, capture=True, timeout=None, stdout=None):
        cmd = self._base() + ["bash", "-c", script]
        r = subprocess.run(cmd, env=self.env, input=input, timeout=timeout,
                           stdout=stdout if stdout is not None else (subprocess.PIPE if capture else None),
                           stderr=subprocess.PIPE if capture else None)
        if check and r.returncode != 0:
            err = (r.stderr or b"").decode(errors="replace")[-2000:]
            raise ScbuildError("VM command failed (%d): %s\n%s" % (r.returncode, script[:200], err))
        return r

    def popen(self, script, **kw):
        return subprocess.Popen(self._base() + ["bash", "-c", script], env=self.env, **kw)

    def sync_agent(self):
        """Install the guest agent if its hash differs (pins the agent per run)."""
        want = sha256_path(GUEST_AGENT)
        r = self.sh("sha256sum %s 2>/dev/null | cut -d' ' -f1" % GUEST_AGENT_PATH, check=False)
        if r.stdout.decode().strip() != want:
            self.sh("cat > %s.tmp && mv %s.tmp %s && chmod 755 %s" % ((GUEST_AGENT_PATH,) * 4),
                    input=GUEST_AGENT.read_bytes())
        return want

    def agent(self, *args, input=None, check=True, timeout=None):
        q = " ".join(shlex.quote(a) for a in args)
        r = self.sh("python3 %s %s" % (GUEST_AGENT_PATH, q), input=input, check=check, timeout=timeout)
        if r.returncode != 0:
            return None
        lines = [x for x in r.stdout.decode().splitlines() if x.startswith("{")]
        return json.loads(lines[-1]) if lines else None

    def facts(self):
        f = self.agent("facts")
        return GuestFacts(free_gb=f["disk_free"] / 1e9, mem_available_mb=f["mem_available"] // 2**20,
                          mem_total_mb=f["mem_total"] // 2**20, cpus=f["cpus"],
                          running=f["running_jobs"]), f


class Nas:
    def __init__(self, cfg):
        self.cfg = cfg

    def _ssh(self, *, batch=True):
        return ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", self.cfg.nas_host]

    def path(self, rel):
        if rel.startswith("/") or ".." in rel.split("/"):
            raise ScbuildError("refusing NAS path %r" % rel)
        return "%s/%s" % (self.cfg.nas_root, rel)

    def sh(self, script, check=True, input=None, stdout=subprocess.PIPE, timeout=None):
        r = subprocess.run(self._ssh() + [script], input=input, stdout=stdout,
                           stderr=subprocess.PIPE, timeout=timeout)
        if check and r.returncode != 0:
            raise ScbuildError("NAS command failed (%d): %s\n%s"
                               % (r.returncode, script[:200], r.stderr.decode(errors="replace")[-1500:]))
        return r

    def reachable(self):
        try:
            r = subprocess.run(self._ssh() + ["test -d %s" % shlex.quote(self.cfg.nas_root)],
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
            return r.returncode == 0
        except (subprocess.TimeoutExpired, OSError):
            return False

    def sha256(self, rel):
        r = self.sh("sha256sum %s" % shlex.quote(self.path(rel)))
        return r.stdout.decode().split()[0]

    def exists(self, rel):
        return self.sh("test -e %s" % shlex.quote(self.path(rel)), check=False).returncode == 0

    def cat_popen(self, rel):
        return subprocess.Popen(self._ssh() + ["cat %s" % shlex.quote(self.path(rel))],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def put_stream(self, rel, src_stdout, expected_sha256=None):
        """Write a stream to rel atomically. Returns the NAS sha256 of the stored object.

        The stream lands in a unique partial file, is hashed on the NAS, and is renamed into
        place only if the hash matches expected_sha256 (when given) and rel does not already
        exist. An existing object is never replaced; it is re-hashed and must match.
        """
        p = self.path(rel)
        part = "%s.partial-%s" % (p, os.urandom(6).hex())
        qp, qt = shlex.quote(p), shlex.quote(part)
        exp = shlex.quote(expected_sha256 or "")
        script = ("set -e; umask 077; mkdir -p \"$(dirname %s)\"; cat > %s; "
                  "got=$(sha256sum %s | cut -d' ' -f1); "
                  "if [ -n %s ] && [ \"$got\" != %s ]; then rm -f %s; echo \"mismatch $got\" >&2; exit 3; fi; "
                  "if [ -e %s ]; then rm -f %s; have=$(sha256sum %s | cut -d' ' -f1); "
                  "[ \"$have\" = \"$got\" ] || { echo \"existing object differs: $have\" >&2; exit 4; }; "
                  "else mv %s %s; fi; echo \"$got\""
                  % (qp, qt, qt, exp, exp, qt, qp, qt, qp, qt, qp))
        r = subprocess.run(self._ssh() + [script], stdin=src_stdout, capture_output=True)
        if r.returncode != 0:
            raise ScbuildError("NAS write refused (%d): %s" % (r.returncode, r.stderr.decode(errors="replace")[-1500:]))
        return r.stdout.decode().strip()


    def ingest_stream(self, src_stdout, staging="cas/staging"):
        """Store a stream in the CAS under its own NAS-computed SHA-256. Returns (sha256, size).

        For content whose hash is not known before transfer (e.g. a tar of a directory).
        The stream lands in a unique staging file; the NAS hashes it; it is renamed to
        cas/sha256/<aa>/<sha> only if that object is absent, otherwise the existing object
        is re-hashed and must match. Nothing is ever overwritten.
        """
        st = self.path(staging)
        part = "%s/ingest-%s.partial" % (st, os.urandom(6).hex())
        q, qs, root = shlex.quote(part), shlex.quote(st), shlex.quote(self.path("cas/sha256"))
        script = ("set -e; umask 077; mkdir -p %s; cat > %s; "
                  "got=$(sha256sum %s | cut -d' ' -f1); size=$(wc -c < %s | tr -d ' '); "
                  "pre=$(echo \"$got\" | cut -c1-2); final=%s/$pre/$got; "
                  "if [ -e \"$final\" ]; then rm -f %s; have=$(sha256sum \"$final\" | cut -d' ' -f1); "
                  "[ \"$have\" = \"$got\" ] || { echo \"existing object differs\" >&2; exit 4; }; "
                  "else mkdir -p %s/$pre; mv %s \"$final\"; chmod a-w \"$final\"; fi; echo \"$got $size\""
                  % (qs, q, q, q, root, q, root, q))
        r = subprocess.run(self._ssh() + [script], stdin=src_stdout, capture_output=True)
        if r.returncode != 0:
            raise ScbuildError("NAS ingest refused (%d): %s" % (r.returncode, r.stderr.decode(errors="replace")[-1500:]))
        sha, size = r.stdout.decode().split()
        return sha, int(size)


class Host:
    @staticmethod
    def free_gb(path):
        st = os.statvfs(path)
        return st.f_bavail * st.f_frsize / 1e9

    @staticmethod
    def memory_level():
        r = subprocess.run(["sysctl", "-n", "kern.memorystatus_level"], capture_output=True, text=True)
        try:
            return int(r.stdout.strip())
        except ValueError:
            return 100

    @staticmethod
    def load():
        return os.getloadavg()

    @classmethod
    def facts(cls, cfg, nas):
        return HostFacts(free_gb=cls.free_gb(cfg.home), memory_level=cls.memory_level(),
                         nas_ok=nas.reachable())

    @staticmethod
    def other_vms():
        """Report other Lima/UTM VMs so their memory is visible to the operator."""
        found = []
        for home in [Path.home() / ".lima-y5", Path.home() / ".e5-build-20261121", Path.home() / ".lima"]:
            if not home.exists():
                continue
            r = subprocess.run(["limactl", "list", "--format", "{{.Name}} {{.Status}} {{.CPUs}} {{.Memory}}"],
                               env=dict(os.environ, LIMA_HOME=str(home)), capture_output=True, text=True)
            for line in r.stdout.split("\n"):
                if line.strip():
                    n, s, c, m = line.split()
                    found.append({"lima_home": str(home), "name": n, "status": s, "cpus": int(c),
                                  "memory_gib": int(m) / 2**30})
        utm = "/Applications/UTM.app/Contents/MacOS/utmctl"
        if os.path.exists(utm):
            r = subprocess.run([utm, "list"], capture_output=True, text=True)
            for line in r.stdout.splitlines()[1:]:
                parts = line.split(None, 2)
                if len(parts) == 3:
                    found.append({"utm": parts[2], "status": parts[1]})
        qemu = subprocess.run(["pgrep", "-fl", "qemu-system|qemu-launch"], capture_output=True, text=True)
        for line in qemu.stdout.splitlines():
            found.append({"process": line[:120]})
        return found
