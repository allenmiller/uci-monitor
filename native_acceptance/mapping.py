"""Kepler P fixtures only. No mount changes and no provider calls."""
import os
from pathlib import Path
import re
import threading

from .contract import ROOT, check, digest, require
from .observe import descriptor

CASES = ("D2.baseline", "F3.namespace", "F3.profile")
KERNEL = "6.12.117+deb13-arm64"
PROC = Path("/proc/thread-self")


def targets(p):
    return (Path("/"), ROOT / "a", ROOT / "b", ROOT / p["run"] / "parent" / "leaf")


def namespace():
    return {n: (PROC / "ns" / n).stat().st_ino for n in ("mnt", "user", "pid")}


def thread_sample(p):
    """Single-threaded restricted child. Compare proc identities within the same PID view."""
    tid = threading.get_native_id()
    task = Path("/proc/self/task") / str(tid)
    require(PROC.samefile(task) and os.getpid() == tid, "mapping.thread")
    fields = dict(line.split(":", 1) for line in (PROC / "status").read_text().splitlines())
    require(int(fields["Pid"]) == tid and int(fields["Tgid"]) == os.getpid()
            and int(fields["PPid"]) == os.getppid() and int(fields["TracerPid"]) == 0
            and int(fields["Threads"]) == int(fields["NoNewPrivs"]) == 1
            and not fields["Groups"].split()
            and all(int(fields[k], 16) == 0 for k in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")),
            "mapping.profile")
    result = dict(tid=tid, pid=os.getpid(), parent=os.getppid(), namespace=namespace())
    for name in ("uid", "gid"):
        ids = list(map(int, fields[name.capitalize()].split()))
        require(ids == [p[name]] * 4, "mapping.ids")
        raw = (PROC / (name + "_map")).read_bytes()
        require(raw == (task / (name + "_map")).read_bytes()
                and digest(raw) == p[name + "_map"], "mapping.thread-map")
        result[name] = ids
    return result


def capture(p):
    """Parent sample with all four descriptors open across the mountinfo read."""
    ns = namespace()
    require(os.uname().release == KERNEL and ns["mnt"] == p["namespace"] != p["initial_namespace"]
            and ns["user"] == p["user_namespace"]
            and all((PROC / "ns" / n).samefile(Path("/proc/1/ns") / n) for n in ("pid", "user")),
            "mapping.namespace")
    maps = {}
    for key in ("uid_map", "gid_map"):
        raw = (PROC / key).read_bytes()
        require(raw == (Path("/proc/1") / key).read_bytes() and digest(raw) == p[key]
                and raw.split() == [b"0", b"0", b"4294967295"], "mapping.initial")
        maps[key] = raw.decode("ascii")
    paths = targets(p)
    fds = []
    try:
        for path in paths:
            fds.append(os.open(path, os.O_DIRECTORY | os.O_PATH | os.O_NOFOLLOW))
        ids = [descriptor(fd) for fd in fds]
        with (PROC / "mountinfo").open("rb") as stream:
            data = stream.read(1048577)
        require(len(data) <= 1048576 and data.endswith(b"\n"), "mapping.bounds")
        rows = {}
        points = {str(path) for path in paths} | {"/proc"}
        seen = set()
        for raw in data.splitlines(keepends=True):
            fields = raw.split()
            require(len(fields) >= 10 and fields[0] not in seen, "mapping.format")
            seen.add(fields[0])
            point = os.fsdecode(fields[4])
            if point in points:
                require(point not in rows and len(raw) <= 4096, "mapping.ambiguous")
                rows[point] = raw.decode("ascii")
        require(ids == [descriptor(fd) for fd in fds] and ns == namespace(), "mapping.drift")
        return dict(rows=rows, descriptors=ids, namespace=ns, maps=maps, parent=os.getpid())
    finally:
        for fd in reversed(fds):
            os.close(fd)


def validate(p, sample):
    paths = targets(p)
    rows = sample["rows"]
    require(set(rows) == {"/proc", *map(str, paths)} and len(sample["descriptors"]) == 4,
            "mapping.coverage")
    ns = sample["namespace"]
    require(ns["mnt"] == p["namespace"] != p["initial_namespace"] and ns["user"] == p["user_namespace"]
            and type(ns["pid"]) is int and ns["pid"] > 0, "mapping.view")
    for key in ("uid_map", "gid_map"):
        raw = sample["maps"][key].encode("ascii")
        require(digest(raw) == p[key] and raw.split() == [b"0", b"0", b"4294967295"], "mapping.maps")
    # Debian linux 6.12.117-1, fs/proc_namespace.c, show_vfsmnt_opts:
    # idmapped is a token of field six, not one of the optional tagged fields.
    parsed = []
    for index, path in enumerate((*paths, Path("/proc"))):
        line = rows[str(path)]
        require(re.fullmatch(r"[!-~]+(?: [!-~]+)+\n", line), "mapping.row")
        f = line.split()
        require(len(f) == 10 and f[6] == "-" and f[3:5] == ["/", str(path)]
                and all(re.fullmatch("[1-9][0-9]*", v) for v in f[:2]), "mapping.fields")
        opts = f[5].split(",")
        require(opts[0] == "rw" and len(opts) == len(set(opts))
                and set(opts) <= {"rw", "nosuid", "nodev", "noexec", "relatime", "noatime",
                                  "nodiratime", "nosymfollow"}
                and f[9].split(",")[0] == "rw", "mapping.options")
        mid, parent = map(int, f[:2])
        if index == 4:
            require(f[7] == "proc" and parent == parsed[0][1] and f[2].startswith("0:")
                    and mid not in {r[1] for r in parsed}, "mapping.proc")
            break
        disk = p[("system", "a", "b", "a")[index]]
        source = "/dev/" + disk["node"] + ("1" if index else "3")
        require(f[2] == disk["device"] and f[7:9] == ["ext4", source], "mapping.device")
        major, minor = map(int, f[2].split(":"))
        require(major == 254 and minor < 256, "mapping.virtio")
        d = sample["descriptors"][index]
        require(len(d) == 6 and all(type(x) is int for x in d) and d[0] >> 12 == 4
                and d[3:] == [(major << 8) | minor, 2, mid], "mapping.descriptor")
        if index:
            require(parent == parsed[0][1] and {"nosuid", "nodev", "noexec"} <= set(opts),
                    "mapping.attachment")
        parsed.append([len(path.parts), mid, parent, f[2], "/", "ext4", "rw", "rw"])
    require(len({r[1] for r in parsed}) == 4 and sample["descriptors"][1][:5] ==
            sample["descriptors"][3][:5], "mapping.alias")
    return parsed[0], parsed[3]


def reconcile(p, record, pid):
    first, last = record["mount_evidence"]
    check(first == last and record["observer_pid"] == pid and type(pid) is int and pid > 0,
          "mapping.changed")
    root, leaf = validate(p, first)
    obs = record["observations"]
    layer, = record["layers"]
    target = first["descriptors"][3]
    check(obs["kernel"] == KERNEL and obs["before"] == obs["after"] == [root, leaf]
          and list(layer["mounted"][0]) == leaf[:6] and list(layer["mounted"][1:]) == target[3:5]
          and list(layer["covered"][0]) == root[:6], "mapping.layer")
    w0, w1 = obs["walks"]
    check(target[:3] == [0o40700, p["uid"], p["gid"]]
          and w0 == w1 and len(w0) == leaf[0] and w0[-1] == target and w0[0] == first["descriptors"][0]
          and all(d[3] == w0[0][3] and d[5] == root[1] for d in w0[:-1])
          and obs["conversions"] == [[i, len(w0)-1, target, target] for i in (1, 2)], "mapping.walk")
    before, after = obs["thread_samples"]
    check(before == after == dict(parent=first["parent"], pid=pid, tid=pid, namespace=first["namespace"],
                                  uid=[p["uid"]]*4, gid=[p["gid"]]*4)
          and obs["tid"] == pid and obs["namespace"] == first["namespace"]
          and obs["maps"] == {k: first["maps"][k + "_map"].split() for k in ("uid", "gid")},
          "mapping.thread-binding")
