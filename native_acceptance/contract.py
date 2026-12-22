"""One reviewed request per disposable environment. No target discovery."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time
from uuid import UUID

from .matrix import select

ROOT = Path("/var/lib/storage-acceptance")
OUT = Path("/run/storage-acceptance")
FIELDS = set("""case environment role run application runner application_sha runner_sha
provenance regression headers boot initial_namespace namespace user_namespace uid_map gid_map uid gid system a b approval deadline""".split())


class Blocked(Exception):
    """Unverified prerequisite."""


class Failed(Exception):
    """Observed contradiction."""


def checkpoint(exc, fallback):
    return getattr(exc, "checkpoint", fallback) if isinstance(exc, (Blocked, Failed)) else fallback


def require(condition, code="prerequisite"):
    if not condition:
        error = Blocked()
        error.checkpoint = code
        raise error


def check(condition, code="comparison"):
    if not condition:
        error = Failed()
        error.checkpoint = code
        raise error


def digest(data):
    return hashlib.sha256(data).hexdigest()


def unique(items):
    require(len(items) == len(dict(items)))
    return dict(items)


def load(raw, pin):
    require(len(raw) <= 8192 and digest(raw) == pin)
    p = json.loads(raw, object_pairs_hook=unique)
    require(set(p) == FIELDS)
    privilege = select(p["case"], p["environment"], p["role"])
    require(re.fullmatch("[a-z][a-z0-9-]{2,31}", p["run"]))
    for key in ("application", "runner", "application_sha", "runner_sha",
                "provenance", "regression", "headers"):
        require(re.fullmatch("[a-f0-9]{40}" if key in ("application", "runner")
                             else "[a-f0-9]{64}", p[key]))
    for key in ("uid", "gid", "user_namespace", "initial_namespace", "namespace", "deadline"):
        require(type(p[key]) is int and p[key] > 0)
    require(1000 <= p["uid"] < 60000 and 1000 <= p["gid"] < 60000)
    require(p["namespace"] != p["initial_namespace"])
    for key in ("uid_map", "gid_map"):
        require(re.fullmatch("[a-f0-9]{64}", p[key]))
    require(p["deadline"] <= (900 if p["case"] == "F4.cycles" else 90))
    require(p["approval"] == "/".join((privilege, p["run"], p["case"], p["role"])))
    require(str(UUID(p["boot"])) == p["boot"] and UUID(p["boot"]).int)
    for key in ("system", "a", "b"):
        disk = p[key]
        require(set(disk) == {"node", "serial", "uuid", "device"})
        require(re.fullmatch("vd[a-z]", disk["node"]))
        require(re.fullmatch("[A-Za-z0-9._-]{1,20}", disk["serial"]))
        require(re.fullmatch("[0-9]+:[0-9]+", disk["device"]))
        require(str(UUID(disk["uuid"])) == disk["uuid"] and UUID(disk["uuid"]).int)
    for field in ("node", "serial", "uuid", "device"):
        require(len({p[k][field] for k in ("system", "a", "b")}) == 3)
    return p


def source_hash(directory):
    files = sorted(directory.rglob("*.py"))
    require(files and not any(f.is_symlink() for f in files))
    return digest(b"".join(str(f.relative_to(directory)).encode() + b"\0" +
                           digest(f.read_bytes()).encode() + b"\n" for f in files))


def inspect_guest(p):
    corroborate(p, OUT)
    require(os.uname().machine == "aarch64" and os.uname().sysname == "Linux", "contract.platform")
    require(Path("/proc/sys/kernel/random/boot_id").read_text().strip() == p["boot"], "contract.boot")
    require(os.stat("/proc/self/ns/mnt").st_ino == p["namespace"]
            != p["initial_namespace"], "contract.namespace")
    require(os.stat("/proc/self/ns/user").st_ino == p["user_namespace"], "contract.user-namespace")
    for key in ("uid_map", "gid_map"):
        require(digest(Path("/proc/self", key).read_bytes()) == p[key], "contract.mapping")
    require(not Path("/proc/net/route").read_text().splitlines()[1:], "contract.routes")
    if os.getuid() == 0:
        require(os.stat("/proc/1/ns/mnt").st_ino == p["initial_namespace"], "contract.initial-namespace")
    if p["case"] == "D2.translated":
        from .translated import check_parent
        check_parent(p)
    require(os.listdir("/sys/class/net") == ["lo"], "contract.isolation")
    table = Path("/proc/self/mountinfo").read_text().splitlines()
    require(all("shared:" not in line and "master:" not in line and
                line.split(" - ")[1].split()[0] not in ("9p", "virtiofs", "fuse.sshfs")
                for line in table), "contract.propagation")
    require([row.split()[-3] for row in table if row.split()[4] == "/proc"] == ["proc"], "contract.proc")
    require([row.split()[-3] for row in table if row.split()[4] == "/run"] == ["tmpfs"], "contract.tmpfs")
    require(not any(row.split()[4].startswith(str(OUT)) for row in table), "contract.evidence-alias")
    for key in ("system", "a", "b"):
        disk = p[key]
        base = Path("/sys/class/block") / disk["node"]
        require((base / "serial").read_text().strip() == disk["serial"], "contract.disk-serial")
        require("virtio" in str(base.resolve(strict=True)), "contract.disk-transport")
        if key == "system":
            require([r.split()[2] for r in table if r.split()[4] == "/"] == [disk["device"]], "contract.root-device")
            require(any((part / "dev").read_text().strip() == disk["device"]
                        for part in base.glob(base.name + "*") if (part / "partition").exists()), "contract.root-parent")
        else:
            part = base / (base.name + "1")
            require((part / "dev").read_text().strip() == disk["device"], "contract.partition-device")
            require(int((part / "start").read_text()) == 2048, "contract.partition-start")
            require(int((base / "size").read_text()) == 8388608, "contract.disk-size")
            require(not os.listdir(base / "holders") and not os.listdir(part / "holders"), "contract.holders")
            require([x.name for x in base.glob(base.name + "*") if (x / "partition").exists()]
                    == [part.name], "contract.partition-count")
            require(Path("/dev/disk/by-uuid", disk["uuid"]).resolve(strict=True)
                    == Path("/dev", part.name), "contract.partition-uuid")
    here = Path(__file__).resolve().parent
    require(source_hash(here) == p["runner_sha"], "contract.runner-hash")
    require(source_hash(here.parent / "uci_monitor") == p["application_sha"], "contract.application-hash")


def reserve(directory, p):
    require(directory.resolve(strict=True) == directory)
    info = directory.stat()
    require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700)
    name = "-".join(p[k] for k in ("run", "environment", "case", "role"))
    target = directory / name
    target.mkdir(mode=0o700)
    return target


def publish(target, name, obj):
    raw = json.dumps(obj, sort_keys=True, allow_nan=False).encode() + b"\n"
    require(len(raw) <= 65536)
    partial = target / (name + ".pending")
    with os.fdopen(os.open(partial, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    os.link(partial, target / name)
    partial.unlink()
    return digest(raw)


def run(p, pin, target, actor):
    start = time.monotonic()
    end = start + p["deadline"]
    record = {k: p[k] for k in ("run", "environment", "case", "role", "application",
                                "runner", "provenance", "regression", "headers")}
    record.update(expected=p["case"], scope=p["approval"].split("/")[0], schema=1,
                  request=pin, utc=time.time(), execution="NOT_RUN",
                  cleanup="NOT_RUN", status="BLOCKED", phase="preflight",
                  preconditions=False, observations={}, reason="prerequisite")
    publish(target, "started.json", record)
    try:
        actor.prepare(p, end, record)
        record.update(phase="observe", preconditions=True, execution="uncertain")
        require(time.monotonic() < end, "deadline.expired")
        actor.observe(p, end, record)
        require(time.monotonic() < end, "deadline.expired")
        record.update(execution="PASS", phase="cleanup", cleanup="uncertain")
        try:
            actor.cleanup(p, end, record)
        except Exception as exc:
            if p["case"] == "D2.translated" and not isinstance(exc, Failed):
                # An incomplete translated control is uncertain, even during cleanup.
                raise
            check(False, checkpoint(exc, "cleanup.operation"))
        require(time.monotonic() < end, "deadline.expired")
        record.update(cleanup="PASS", status="PASS", reason="verified", phase="complete")
    except Failed as exc:
        record["checkpoint"] = checkpoint(exc, record["phase"] + ".exception")
        record.update(status="FAIL", reason="contradiction")
        record["cleanup" if record["phase"] == "cleanup" else "execution"] = "FAIL"
    except Blocked as exc:
        record["checkpoint"] = checkpoint(exc, record["phase"] + ".exception")
        record["reason"] = "prerequisite-or-limit"
    except BaseException as exc:
        record["checkpoint"] = checkpoint(exc, record["phase"] + ".exception")
        record["reason"] = "interrupted-or-unknown"
    record["finished_utc"] = time.time()
    record["clock"] = "unverified"
    record["elapsed"] = time.monotonic() - start
    record["retain"] = record["status"] != "PASS"
    checksum = publish(target, "private.json", record)
    summary = {k: record[k] for k in ("case", "environment", "role", "execution",
                                     "cleanup", "status", "reason")}
    publish(target, "summary.json", dict(summary, sha256=checksum))
    return summary


def corroborate(p, directory):
    """Read independently reviewed companion records before any fixture change."""
    proofs = {}
    for key in ("provenance", "headers", "regression"):
        path = directory / (key + ".json")
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and not info.st_mode & 0o022
                and info.st_uid == 0 and info.st_size <= 16384)
        raw = path.read_bytes()
        require(digest(raw) == p[key], "proof.digest." + key)
        proofs[key] = json.loads(raw, object_pairs_hook=unique)
    compare_proofs(p, proofs)


def compare_proofs(p, proofs):
    provenance = proofs["provenance"]
    for field in ("system", "a", "b", "boot", "run", "application", "runner", "application_sha",
                  "runner_sha", "uid", "gid", "uid_map", "gid_map", "user_namespace",
                  "namespace", "initial_namespace", "approval"):
        require(provenance[field] == p[field], "proof." + field)
    for flag in ("disposable", "private_backing", "isolated", "no_passthrough",
                 "protected_system", "exclusive", "markers_verified", "recovery_ready",
                 "watchdog", "proc_verified", "mapping_verified", "no_quota"):
        require(provenance[flag] is True, "proof." + flag)
    require(re.fullmatch("[a-f0-9]{64}", provenance["inventory"]))
    require(proofs["regression"]["application"] == p["application"] and
            proofs["regression"]["status"] == "PASS" and
            re.fullmatch("[a-f0-9]{64}", proofs["regression"]["record"]), "contract.regression")
    headers = proofs["headers"]
    require(headers["abi"] == "aarch64" and headers["faccessat2"] == 439 and
            headers["flags"] == 0x1200 and headers["getfsuuid"] == 0x80111500
            and headers["fstatfs"] == 44 and re.fullmatch("[a-f0-9]{64}", headers["record"]), "contract.abi")
    if p["case"].startswith("A3."):
        require(provenance.get("filter_allows_faccessat2") is True and
                re.fullmatch("[a-f0-9]{64}", provenance.get("filter_record", "")),
                "proof.access-filter")
    if p["case"] in ("F3.profile", "F3.namespace", "B3.restored", "D2.translated"):
        require(re.fullmatch("[a-f0-9]{64}", provenance["prior_record"]))
        if p["case"] == "D2.translated":
            from .translated import check_provenance
            check_provenance(p, provenance, proofs["regression"])
        if p["case"] == "F3.profile":
            require(provenance["prior_uid"] != p["uid"])
        if p["case"] == "F3.namespace":
            require(provenance["prior_namespace"] != p["namespace"])
