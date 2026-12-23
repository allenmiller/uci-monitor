"""One disposable private mount namespace. Never open a block device for writing."""
from contextlib import contextmanager
import ctypes
import errno
import json
from select import select as readable
import socket
import secrets
import os
from pathlib import Path
import stat
import subprocess
import time

from .boundary import Boundary, CASES as SUPERBLOCK_CASES
from .boundary import encode, process, receive, remaining, send
from .contract import unique, ROOT, Failed, checkpoint, require, check, digest, inspect_guest
from .matrix import select
from . import mapping, transitions
from .observe import READ_ONLY_CASES, mount, counters, mount_id

A, B = ROOT / "a", ROOT / "b"
CHANGES = {"F1.allocation", "F2.object", "F2.mount", "F2.restriction",
           "G3.disputed", "G4.prefix", "B5.churn"}
ABSENT = {"B3.absent", "D3.fallback", "D4.fallback", "G3.absent"}
ROOTED = {"B1.root", "F2.object"}


def tool(end, name, *args):
    remaining = end - time.monotonic()
    require(remaining > 0)
    return subprocess.run(["/usr/bin/" + name, *args], check=True, timeout=min(5, remaining),
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, env={"LC_ALL": "C", "PATH": "/usr/bin:/usr/sbin"}).stdout


def identity(path):
    s = path.lstat()
    return s.st_dev, s.st_ino, s.st_mode, s.st_uid, s.st_gid


def secure(path):
    require(path.resolve(strict=True) == path)
    for part in (path, *path.parents):
        item = part.lstat()
        require(stat.S_ISDIR(item.st_mode) and item.st_uid == 0 and not item.st_mode & 0o022)


def validate(p):
    inspect_guest(p)
    secure(ROOT)
    require(not os.listxattr(ROOT))
    require([line.split()[4] for line in Path("/proc/self/mountinfo").read_text().splitlines()
             if line.split()[4].startswith(str(ROOT) + "/")] in
            ([str(A), str(B)], [str(B), str(A)]))
    require(not any(row.split()[2] in (p["a"]["device"], p["b"]["device"])
                    for row in Path("/proc/1/mountinfo").read_text().splitlines()))
    require(mount(ROOT) == mount(Path("/")))
    require(sorted(x.name for x in ROOT.iterdir()) == ["a", "b"])
    require(set(x.name for x in Path("/sys/class/block").glob("vd?")
                if len(x.name) == 3) == {p[k]["node"] for k in ("a", "b", "system")})
    for key, path in (("a", A), ("b", B)):
        secure(path)
        rows = mount(path)
        require(len(rows) == 2 and rows[-1][0] == len(path.parts))
        require(rows[-1][3:] == (p[key]["device"], "/", "ext4", "rw", "rw"))
        require(path.stat().st_ino == 2 and path.stat().st_gid == 0)
        require(not os.listxattr(path))
        lines = Path("/proc/self/mountinfo").read_text().splitlines()
        row, = [r.split() for r in lines if r.split()[2] == p[key]["device"]]
        require({"nodev", "nosuid", "noexec"} <= set(row[5].split(",")))
        require(not any(r.split()[4].startswith(str(path) + "/") for r in lines))
    root = Path("/dev/disk/by-uuid", p["system"]["uuid"]).resolve(strict=True).stat()
    require(stat.S_ISBLK(root.st_mode) and root.st_rdev == ROOT.stat().st_dev)
    require(all(str(ROOT) not in line for line in Path("/proc/swaps").read_text().splitlines()))
    require(os.statvfs(A).f_bavail > 4096 and os.statvfs(B).f_bavail > 4096)


def restrict(p):
    libc = ctypes.CDLL(None)
    for cap in range(int(Path("/proc/sys/kernel/cap_last_cap").read_text()) + 1):
        require(libc.prctl(24, cap, 0, 0, 0) == 0)
    require(libc.prctl(38, 1, 0, 0, 0) == 0)
    os.setgroups([])
    os.setresgid(*([p["gid"]] * 3))
    os.setresuid(*([p["uid"]] * 3))


def visible(path):
    fd = os.open(path, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        mid = mount_id(fd)
        rows = [r for r in mount(path) if r[1] == mid]
        check(len(rows) == 1 and rows[0][3] == f"{os.major(info.st_dev)}:{os.minor(info.st_dev)}",
              "mount.visible-device")
        return rows[0][:6], info.st_dev, info.st_ino
    finally:
        os.close(fd)


def churn_quiet(sock):
    require(not readable([sock], [], [], 0)[0], "churn.unexpected-packet")


def churn_exchange(sock):
    churn_quiet(sock)
    sock.send(b"change")
    require(sock.recv(8) == b"held", "churn.ack")
    churn_quiet(sock)


def verify_churn(p, record):
    """Cross-check the restricted observer against the administrator's owned layers."""
    obs = record["observations"]
    windows = obs["churn"]
    base = ROOT / p["run"]
    depth = len((base / "parent" / "leaf").parts)
    check(record["barrier"] == ["W0", "change", "held", "W1-finalized"]
          and windows["events"] == ["W0", "change", "held", "W1"], "churn.sequence")
    check(windows["target"] == str(base / "other"), "churn.target")
    archive, sibling = json.loads(json.dumps(record["layers"]))
    root, leaf = obs["before"]
    check(obs["before"] == obs["observed_topology"] == obs["after"]
          and root[3] == p["system"]["device"] and sibling["covered"][0] == root[:6]
          and archive["mounted"][0] == leaf[:6], "churn.topology")
    check(len({root[1], leaf[1], sibling["mounted"][0][1]}) == 3, "churn.mount-ids")
    for layer, key, level in ((archive, "a", depth), (sibling, "b", depth - 1)):
        row, dev, ino = layer["mounted"]
        check(row[0] == level and row[2:] == [root[1], p[key]["device"], "/", "ext4"]
              and row[3] == f"{os.major(dev)}:{os.minor(dev)}" and ino == 2, "churn.backing")
    first, last = obs["walks"]
    check(first == last and len(first) == depth and first[-1][3:] ==
          [*archive["mounted"][1:], leaf[1]] and obs["uuid"] == [[0, 17, 16, p["a"]["uuid"]]] * 2,
          "churn.archive")
    indices = [i for i in range(depth - 1) for _ in range(2)] + [depth - 1] * 3
    expected = [[os.X_OK, 0, 0], [os.W_OK, -1, errno.EACCES]] * (depth - 1)
    expected.extend([mode, 0, 0] for mode in (os.X_OK, os.R_OK, os.W_OK))
    for name, origin, state in (("W0", "application", "covered"), ("W1", "runner", "mounted")):
        window = windows[name]
        check(window["origin"] == origin and window["sibling"] == sibling[state]
              and window["walk"] == first, "churn.window")
        check(window["uid"] == p["uid"] and window["gid"] == p["gid"]
              and window["tid"] == obs["tid"] and window["namespace"] ==
              obs["namespace"]["mnt"] == p["namespace"] != p["initial_namespace"], "churn.context")
        check(window["indices"] == obs["indices"] == indices
              and window["access"] == obs["access"] == expected,
              "churn.probes")


def verify_e3(p, record):
    """Compare the restricted W0 sample with the ticket and owned archive bind."""
    obs = record["observations"]
    sample = obs.get("e3")
    require(isinstance(sample, dict), "e3.missing")
    ref = record["reference"]
    check(ref["valid"] == (p["case"] != "G3.wrong") and ref["source"] == "a" and len(ref["mounts"]) == 2
          and [list(row) for row in ref["mounts"]] == obs["before"] == obs["after"],
          "e3.topology")
    root, row = obs["before"]
    allowed = {"writable": {("rw", "rw")}, "bind-ro": {("ro", "rw")},
               "super-ro": {("rw", "ro"), ("ro", "ro")}, "wrong": {("ro", "rw")}}
    flags = tuple(row[6:])
    check(flags in allowed[p["case"].split(".")[1]], "e3.variant")
    check(sample.get("read_only") is ("ro" in flags), "e3.read-only")
    values = sample.get("counters")
    check(sample.get("window") == "W0" and type(sample.get("sample_index")) is int
          and sample["sample_index"] == 0 and obs["iteration"] == obs["cycles"] == 1
          and isinstance(values, list) and len(values) == 7 and all(type(v) is int for v in values)
          and obs["capacity"] == [values],
          "e3.capacity")
    layer, = record["layers"]
    visible_row, dev, inode = layer["mounted"]
    first, last = obs["walks"]
    path = ROOT / p["run"] / "parent" / "leaf"
    check(sample.get("namespace") == obs["namespace"]["mnt"] == p["namespace"]
          != p["initial_namespace"] and first == last and len(first) == len(path.parts)
          and first[-1][3:] == [dev, inode, row[1]] and sample.get("inode") == inode
          and sample.get("mount_id") == row[1] != root[1], "e3.object")
    expected = [len(path.parts), row[1], root[1], p["a"]["device"], "/", "ext4"]
    check(list(visible_row) == row[:6] == expected
          and sample.get("device") == f"{os.major(dev)}:{os.minor(dev)}" == p["a"]["device"]
          and sample.get("uuid") == p["a"]["uuid"]
          and obs["uuid"] == [[0, 17, 16, p["a"]["uuid"]]] * 2, "e3.storage")


def verify_mismatch(p, record):
    obs = record["observations"]
    actual = p["a"]
    check(obs.get("policy_uuid") == p["b"]["uuid"] != actual["uuid"], "mismatch.policy")
    layer, = record["layers"]
    row, dev, inode = layer["mounted"]
    depth = len((ROOT / p["run"] / "parent" / "leaf").parts)
    check(record["reference"]["source"] == "a" and not record["reference"]["valid"]
          and obs["namespace"]["mnt"] == p["namespace"]
          and obs["before"] == obs["after"] and list(row) == obs["before"][-1][:6]
          and row[0] == depth and row[2] == obs["before"][0][1]
          and row[3] == actual["device"] == f"{os.major(dev)}:{os.minor(dev)}"
          and len(obs["walks"]) == 2 and all(len(w) == depth and w[-1][3:] == [dev, inode, row[1]]
                                            for w in obs["walks"])
          and obs["uuid"] == [[0, 17, 16, actual["uuid"]]] * 2, "mismatch.backing")
    reasons = {item.split(":")[0] for item in obs["checks"]}
    check("uuid_mismatch" in reasons and not reasons.intersection(
          {"storage_identity_valid", "filesystem_read_only"}), "mismatch.assessment")
    if p["case"] == "G3.wrong":
        check(obs.get("assessed_capacity") == "unavailable", "mismatch.capacity")


def verify_profile(p, obs):
    uid, gid = p["uid"], p["gid"]
    check(obs.get("expected_identity") == dict(uid=uid + int(p["case"] == "D1.mismatch"),
                                               gid=gid, supplementary_gids=[]), "d1.expected")
    check(obs.get("actual_identity") == dict(uid=[uid]*4, gid=[gid]*4,
                                            supplementary_gids=[]), "d1.actual")


def verify_allocation(p, record):
    item = record["allocation"]
    layer, = record["layers"]
    row, dev, _ = layer["mounted"]
    check(record["barrier"] == ["W0", "change", "held", "W1-finalized"]
          and item["name"] == p["run"] and item["created"] == item["descriptor"] == item["before_unlink"]
          and item["created"][0] == dev and f"{os.major(dev)}:{os.minor(dev)}" == row[3] == p["a"]["device"],
          "allocation.association")
    check(item["synced"] is True and item["unlinked"] is True and item["size"] == 65536
          and item["blocks"] > 0, "allocation.operation")
    try:
        (A / p["run"]).lstat()
    except FileNotFoundError:
        item["absent_after_window"] = True
    else:
        check(False, "allocation.remaining")


def verify_prefix(p, record, *, pending=False):
    obs = record["observations"]
    parent = ROOT / p["run"] / "parent"
    paths = [*reversed(parent.parents), parent]
    first, second = obs["walks"]
    prefix = obs["ancestors"]
    check(first == second and len(prefix) == len(first) == len(paths)
          and first[-1][:3] == [stat.S_IFDIR | 0o775, 0, 0], "prefix.walks")
    for path, component, raw in zip(paths, prefix, first, strict=True):
        check(component == dict(path=str(path), status="present", access=None, object=raw),
              "prefix.projection")
    lower, upper = record["layers"]
    phases = ["W0", "change", "held"]
    check(record["barrier"] == (phases if pending else phases + ["W1-finalized"])
          and lower["mounted"] == upper["covered"]
          and upper["mounted"][0][2] == lower["mounted"][0][1]
          and len(obs["before"]) == 2 and len(obs["after"]) == 3
          and all(r in obs["after"] for r in obs["before"])
          and obs["namespace"]["mnt"] == p["namespace"], "prefix.transition")
    for layer, key, table in ((lower, "a", "before"), (upper, "b", "after")):
        row, dev, _ = layer["mounted"]
        check(list(row) in [r[:6] for r in obs[table]] and row[0] == len(paths)+1
              and row[3] == p[key]["device"] == f"{os.major(dev)}:{os.minor(dev)}",
              "prefix.backing")
    check(list(upper["mounted"][0]) not in [r[:6] for r in obs["before"]], "prefix.new-layer")


def verify_b2(p, record):
    """Compare the child's JSON with the pinned ticket and parent mount observations."""
    obs = record["observations"]
    expected = "b" if p["case"] == "B2.wrong-uuid" else "a"
    check(obs.get("policy_uuid") == p[expected]["uuid"], "b2.policy-uuid")
    if p["case"] != "B2.wrong-type":
        return
    t = obs.get("tmpfs")
    require(isinstance(t, dict), "b2.tmpfs-evidence")
    check(t["namespace"] == obs["namespace"]["mnt"] == p["namespace"]
          != p["initial_namespace"], "b2.namespace")
    path = ROOT / p["run"] / "parent" / "leaf"
    check(t["mountpoint"] == str(path) and t["filesystem"] == "tmpfs"
          and t["root"] == "/", "b2.tmpfs-target")
    row = [len(path.parts), t["mount_id"], t["parent_id"], t["device"], "/", "tmpfs"]
    layer, = record["layers"]
    visible, device, inode = layer["mounted"]
    check(row == list(visible) == obs["before"][-1][:6] == obs["after"][-1][:6]
          and (t["st_dev"], t["inode"]) == (device, inode), "b2.visible-layer")
    options = t["options"]
    required = {"rw", "nosuid", "nodev", "noexec"}
    check(len(set(options)) == len(options)
          and required <= set(options) <= required | {"relatime"}, "b2.mount-options")
    super_options = t["super_options"]
    sizes = [s for s in super_options if s.partition("=")[0] == "size"]
    check("rw" in super_options and "ro" not in super_options and "" not in super_options
          and len(super_options) == len(set(super_options))
          and len(sizes) == 1 and sizes[0].lower() in {"size=1024k", "size=1m", "size=1048576"},
          "b2.super-options")
    check(all(type(t[k]) is int and t[k] > 0 for k in ("blocks", "fragment_bytes", "size_bytes"))
          and t["blocks"] * t["fragment_bytes"] == t["size_bytes"] == 1048576,
          "b2.tmpfs-limit")


# Linux AArch64 syscall and errno numbers, independent of the audit host.
FILTERS = {"A5.filtered": [439, 38], "G2.unavailable": [44, 13]}


def filter_pause(sock, phase, end):
    send(sock, {"ready": phase}, end)
    require(receive(sock, end) == {"resume": phase}, "filter.resume")


def filter_snapshot(pid, parent):
    child = process(pid)
    base = Path("/proc") / str(pid)
    fields = unique([line.split(":", 1) for line in (base / "status").read_text().splitlines()])
    names = ("Pid", "Tgid", "PPid", "Threads", "NoNewPrivs")
    relationship = [int(fields[n]) for n in names]
    require(relationship == [pid, pid, parent[0], 1, 1], "filter.relationship")
    ns = {n: (base / "ns" / n).stat().st_ino for n in ("mnt", "user", "pid")}
    state = [int(fields[n]) for n in ("Seccomp", "Seccomp_filters", "TracerPid")]
    require(process(pid) == child and process(os.getpid()) == parent, "filter.replaced")
    return dict(child=child, parent=parent, namespace=ns, state=state, relationship=relationship)


def filter_identity(p, sample, filtered):
    child, parent, ns = sample["child"], sample["parent"], sample["namespace"]
    require(all(type(x) is int and x > 0 for x in child + parent + list(ns.values()))
            and len(child) == len(parent) == 3 and child[0] != parent[0]
            and child[2] == parent[2] == ns["mnt"] == p["namespace"]
            and set(ns) == {"mnt", "user", "pid"} and ns["user"] == p["user_namespace"],
            "filter.identity")
    require(encode(sample["relationship"]) == encode([child[0], child[0], parent[0], 1, 1]),
            "filter.relationship")
    state = [2, 1, 0] if filtered else [0, 0, 0]
    require(encode(sample["state"]) == encode(state), "filter.state")
    return child, parent, ns


def filter_binding(p, pin, case):
    return dict(ticket=pin, parameters=digest(encode(p)), run=p["run"], role=p["role"],
                case=case, runner=p["runner_sha"], target=FILTERS.get(case))


def filter_exchange(sock, pid, p, witness, end):
    try:
        parent = process(os.getpid())
        for phase in ("before", "after"):
            # Provider execution keeps its original absolute deadline.
            left = (end - time.monotonic_ns()) / 1e9
            require(left > 0 and readable([sock], [], [], left)[0], "filter.timeout")
            require(receive(sock, end) == {"ready": phase}, "filter.phase")
            sample = witness[phase] = filter_snapshot(pid, parent)
            identity = filter_identity(p, sample, phase == "after" and p["case"] in FILTERS)
            if phase == "before":
                initial = identity
            else:
                require(initial == identity, "filter.changed")
            send(sock, {"resume": phase}, end)
        sock.settimeout(remaining(end))
        raw = sock.recv(65537)
        require(0 < len(raw) <= 65536, "filter.result")
    finally:
        # EOF releases a waiting observer even if the snapshot was inaccessible.
        sock.close()
        while True:
            done, status = os.waitpid(pid, os.WNOHANG)
            if done == pid:
                break
            time.sleep(min(.001, remaining(end)))
    return raw, status


def verify_filters(p, pin, record):
    """Replay parent evidence against the issued request and both provider traces."""
    qualification = p["approval"] == "qualification-only"
    require(type(pin) is str and len(pin) == 64 and all(c in "0123456789abcdef" for c in pin)
            and record["qualification" if qualification else "request"] == pin
            and p["case"] in FILTERS and record["stable"] == "coherent", "filter.ticket")
    if qualification:
        require(pin == digest(encode(p)), "filter.qualification")
    else:
        require(p["approval"] == "/".join(("P", p["run"], p["case"], p["role"]))
                and all(record[k] == p[k] for k in ("case", "run", "role", "runner")), "filter.request")
    for control, item in enumerate((record, record["control"])):
        case = "C1.valid" if control else p["case"]
        w, o = item["filter_observation"], item["observations"]
        require(encode(w["binding"]) == encode(filter_binding(p, pin, case))
                and encode(item["child_exit"]) == b"0" and item["expected"] == case, "filter.binding")
        child, parent, ns = filter_identity(p, w["before"], False)
        require((child, parent, ns) == filter_identity(p, w["after"], not control)
                and encode([o["tid"], o["namespace"]]) == encode([child[0], ns]), "filter.provider")
        if control:
            require(parent == supervisor and ns == original_ns and child[0] != observer, "filter.control")
        else:
            supervisor, observer, original_ns = parent, child[0], ns
        unavailable = case == "G2.unavailable"
        if qualification:
            expected = [child[0], parent[0], w["before"]["state"], w["after"]["state"],
                        13 if unavailable else 0]
            require(encode(o["sf"]) == encode(expected) and record["ancestry"][0][0] == parent[0],
                    "filter.corroboration")
        reasons = {r.split(":")[0] for r in o["checks"]}
        require("storage_identity_valid" in reasons and "acquisition_cleanup_failed" not in reasons
                and encode(o["sample_errors"]) == encode([13] if unavailable else [])
                and type(o["capacity"]) is list and len(o["capacity"]) == int(not unavailable)
                and ("capacity_valid" in reasons) == (not unavailable), "filter.capacity")
        if not unavailable:
            counters_seen, = o["capacity"]
            require(len(counters_seen) == 7 and all(type(n) is int for n in counters_seen),
                    "filter.counters")
        if control:
            require(o["state"] == "coherent", "filter.stable")
        else:
            required = ({"archive_group_mismatch", "evidence_unavailable"} if unavailable
                        else {"native_facility_unsupported"})
            require(required <= reasons and o["state"] == "incomplete" and o["retry"] == "operator"
                    and o["readiness"] == ("blocked" if unavailable else "unknown"), "filter.assessment")
        access = [[1, 0, 0], [2, -1, 13]] * 6 + [[1, 0, 0], [4, 0, 0], [2, 0, 0]]
        require(encode(o["access"]) == encode([[1, -1, 38]] if case == "A5.filtered" else access),
                "filter.access")


class Fixture:
    def __init__(self):
        self.translated = False
        self.case = None
        self.layers = []
        self.stack = []
        self.created = []
        self.changed = {}
        self.bound = False
        self.replacement = None

    def remember(self, path):
        self.created.append((path, identity(path)[:2]))

    def directory(self, path):
        path.mkdir(mode=0o755)
        self.remember(path)
        path.chmod(0o755)

    def mode(self, path, uid, gid, mode):
        if path in (A, B):
            self.changed.setdefault(path, identity(path))
        os.chown(path, uid, gid, follow_symlinks=False)
        path.chmod(mode)

    def bind(self, source, target):
        require(source in (A, B, A / self.run_id))
        root = B if source == B else A
        require(identity(root)[:2] == self.before[root][:2])
        require(target in (self.path, self.parent, self.other))
        require(not target.is_symlink() and target.is_dir())
        previous = visible(target)
        tool(self.end, "mount", "-n", "--bind", source, target)
        check(os.path.samefile(source, target))
        self.own_mount(target, previous)

    def own_mount(self, target, previous):
        current = visible(target)
        row = current[0]
        check(row[0] == len(target.parts) and row[2] == previous[0][1]
              and row[1] != previous[0][1], "mount.new-layer")
        self.stack.append((target, current, previous))
        self.layers.append(dict(covered=previous, mounted=current))

    def readonly(self):
        tool(self.end, "mount", "-n", "-o", "remount,bind,ro,nodev,nosuid,noexec", self.path)
        check(mount(self.path)[-1][-2:] == ("ro", "rw"))

    def prepare(self, p, end, record, *, stable=False):
        require(os.getuid() == os.geteuid() == 0)
        validate(p)
        self.end = end
        require(time.monotonic() < end)
        self.filter_ticket = p if p["case"] in FILTERS else None
        self.translated = p["case"] == "D2.translated"
        self.mapping_ticket = p if p["case"] in mapping.CASES else None
        self.run_id = p["run"]
        self.descriptors = len(os.listdir("/proc/self/fd"))
        self.children = Path("/proc/thread-self/children").read_text()
        require(not self.children.strip())
        self.before = {x: identity(x) for x in (A, B, ROOT)}
        self.layers = record["layers"] = []
        self.layout = Path("/proc/self/mountinfo").read_bytes()
        self.case = c = "C1.valid" if stable else p["case"]
        if self.filter_ticket and not stable:
            self.filter_pin = record["qualification" if p["approval"] == "qualification-only" else "request"]
        if c in transitions.CASES:
            transitions.platform_gate()
        if c in SUPERBLOCK_CASES:
            self.boundary = Boundary(p, record, end)
        self.uid, self.gid = uid, gid = p["uid"], p["gid"]
        self.base = ROOT / self.run_id
        self.parent = self.base / "parent"
        self.other = self.base / "other"
        self.path = self.parent / ("test leaf" if c == "B1.escaped" else "leaf")
        record.update(setup=select(c, "V", p["role"]), phase="setup",
                      expected=c, cleanup="uncertain", fixture=digest(self.layout))
        require(not os.path.lexists(self.base))
        require(time.monotonic() < end)
        self.directory(self.base)
        self.directory(self.other)
        if c == "F4.deep":
            while len(self.path.parts) < 32:
                self.directory(self.parent)
                self.parent /= "d"
                self.path = self.parent / "leaf"
        node = self.parent if c.startswith("C2.parent-") else self.path
        if node != self.parent:
            self.directory(self.parent)
        if c.endswith((".link", "-link")):
            node.symlink_to("unused")
        elif c.endswith("-file"):
            node.touch(exist_ok=False)
        elif c == "A2.fifo":
            os.mkfifo(node)
        elif c.endswith(".missing"):
            pass
        else:
            self.directory(node)
        if node.is_symlink() or c.endswith(("-file", ".fifo")):
            self.remember(node)
        self.fallback = identity(self.path) if self.path.is_dir() else None
        if c in transitions.CASES:
            require(self.fallback and self.created[-1] == (self.path, self.fallback[:2])
                    and self.fallback[2:] == (0o40755, 0, 0)
                    and len(mount(self.path)) == 1 and
                    Path("/proc/self/mountinfo").read_bytes() == self.layout,
                    "transition.setup")
            transitions.establish(self, p, record)
        dedicated = not (c in ABSENT | ROOTED or c.startswith(("C2.", "C3."))
                         or c in ("A2.link", "A2.fifo", "B4.intervening"))
        if c in ROOTED:
            self.mode(self.path, uid, gid, 0o700)
            if c == "F2.object":
                self.objects = record["objects"] = dict(original=self.fallback, prepared=identity(self.path))
                check(self.objects["prepared"] == (*self.fallback[:2], stat.S_IFDIR | 0o700, uid, gid),
                      "object.prepared")
        if c == "B4.intervening":
            self.directory(B / "leaf")
            self.bind(B, self.parent)
        if c in ("C3.writable", "C3.unreadable"):
            self.path.chmod(0o777 if c == "C3.writable" else 0o111)
        if c.endswith(".inaccessible"):
            self.parent.chmod(0o700)
        source = B if c == "B2.other-volume" else A
        if dedicated:
            if c == "B2.wrong-type":
                previous = visible(self.path)
                tool(end, "mount", "-n", "-t", "tmpfs", "-o", "size=1m,nodev,nosuid,noexec",
                     "tmpfs", self.path)
                self.own_mount(self.path, previous)
            else:
                if c == "B2.sub-bind":
                    source = A / self.run_id
                    self.directory(source)
                if c == "B3.restored":
                    require(self.fallback and self.fallback[3] == 0
                            and not self.fallback[2] & 0o022 and len(mount(self.path)) == 1)
                    record["before_restore"] = self.fallback
                if c in transitions.MOUNTS:
                    transitions.prepare_mount(self, p)
                else:
                    self.mode(source, uid, gid, 0o700)
                    self.bind(source, self.path)
                if c == "B5.stack":
                    self.bind(B, self.path)
                if c in ("C1.uid", "G2.owner-low"):
                    self.mode(A, 0, gid, 0o750 if c == "G2.owner-low" else 0o700)
                if c in ("C1.gid", "G2.unavailable"):
                    self.mode(A, uid, 0, 0o700)
                if c == "C1.mode":
                    A.chmod(0o710)
                if c == "D3.denied":
                    A.chmod(0o100)
                if c.startswith("C4."):
                    self.mode(A, 0, 0, 0o700)
                    entry = f"u:{uid}" if ".user" in c else f"g:{gid}"
                    mask = "rwx" if c.endswith("allow") else "r-x"
                    tool(end, "setfacl", "-m", f"{entry}:rwx,m::{mask}", A)
                    acl = tool(end, "getfacl", "-ncp", A)
                    named = ("user:" + str(uid) if ".user" in c else "group:" + str(gid)) + ":rwx"
                    check(("mask::" + mask).encode() in acl and named.encode() in acl)
                    record["acl"] = acl.decode()
                if c.endswith(("bind-ro", ".readonly", ".wrong")):
                    self.readonly()
                if c.endswith("super-ro"):
                    self.superblock("ro")
        if c == "C1.owner":
            self.mode(self.parent, uid, gid, 0o755)
        if c in ("C1.group", "G4.prefix", "C1.other"):
            self.parent.chmod(0o757 if c == "C1.other" else 0o775)
        self.reference = self.facts(source, dedicated)
        if node.is_symlink() or node.is_file() or c == "A2.fifo":
            self.reference["terminal"] = identity(node)
        if c == "B5.stack":
            self.reference["visible"] = visible(self.path)[0][1]
            check(self.reference["visible"] == self.stack[-1][1][0][1], "mount.stack-owner")
        record["reference"] = self.reference

    def superblock(self, flag):
        require(self.case in SUPERBLOCK_CASES and len(self.stack) == 1)
        target, owned, _ = self.stack[0]
        require(target == self.path and visible(target) == owned and os.path.samefile(A, target),
                "boundary.layer")
        self.boundary.record["superblock_state"] = "uncertain"
        self.boundary.transition(flag)
        check(mount(A)[-1][-1] == flag)
        self.boundary.record["superblock_state"] = flag

    def facts(self, source, dedicated):
        c = self.case
        rows = mount(self.path)
        valid = (dedicated or c in ROOTED) and c not in {
            "B2.wrong-type", "B2.sub-bind", "B2.wrong-uuid", "B2.other-volume", "B5.stack",
            "C1.uid", "C1.owner", "C1.group", "C1.other", "D3.denied", "D4.unexplained",
            "F2.object", "F2.mount", "F2.restriction", "F4.pressure", "G2.invalid",
            "G3.wrong", "G3.disputed", "G4.prefix"}
        return dict(source="system" if c in ROOTED else "b" if source == B else "a",
                    mounts=rows, valid=valid, counters=counters(os.statvfs(source)),
                    leaf=identity(self.path) if self.path.is_symlink() or self.path.exists() else None)

    def transition(self, anchors=None, recheck=None):
        require(self.case in CHANGES and not self.bound)
        self.bound = True
        require(identity(A)[:2] == self.before[A][:2] and identity(B)[:2] == self.before[B][:2], "fixtures.transition-source")
        if self.case not in transitions.CASES:
            mount(self.path)
        if self.case == "F2.object":
            check(identity(self.path) == self.objects["prepared"] and
                  not os.path.lexists(self.other / "initial"), "object.before-rename")
            require(callable(recheck), "transition.no-witness")
            owner = transitions.Replacement(self)
            try:
                owner.change(recheck)
                self.replacement = owner
            except BaseException:
                owner.close()
                raise
        elif self.case in transitions.MOUNTS:
            require(anchors is not None and callable(recheck), "transition.no-witness")
            transitions.change_mount(self, anchors, recheck)
        elif self.case == "B5.churn":
            self.bind(B, self.other)
            check(mount(self.other)[-1][3] == mount(B)[-1][3], "fixtures.unrelated-bind")
        else:
            require(self.case == "F1.allocation")
            require(os.path.samefile(A, self.path))
            extra = A / self.run_id
            with extra.open("xb") as f:
                self.remember(extra)
                self.allocation = dict(name=extra.name, created=self.created[-1][1])
                f.write(bytes(65536))
                f.flush()
                os.fsync(f.fileno())
                info = os.fstat(f.fileno())
                self.allocation.update(synced=True, descriptor=(info.st_dev, info.st_ino),
                                       size=info.st_size, blocks=info.st_blocks)
                check(info.st_blocks > 0 and info.st_size == 65536 and
                      (info.st_dev, info.st_ino) == self.created[-1][1], "allocation.descriptor")
            self.allocation["before_unlink"] = identity(extra)[:2]
            check(self.allocation["before_unlink"] == self.created[-1][1], "allocation.path")
            extra.unlink()
            self.allocation["unlinked"] = True
            self.created.pop()

    def observe(self, p, end, record):
        try:
            self.child(p, record, self.case in CHANGES)
        except BaseException:
            if self.replacement is not None:
                self.replacement.close()
            raise

    def child(self, p, record, change):
        from .observe import observe
        if self.translated:
            from .translated import collect
            require(not change and self.case in ("C1.valid", "D2.translated"))
            return collect(p, self.path, self.reference, self.end, record)
        mapped = self.mapping_ticket
        if mapped:
            first = mapping.capture(mapped)
            mapping.validate(mapped, first)
            record["mount_evidence"] = [first]
        ticket = self.filter_ticket
        if ticket:
            end = int(self.end * 1e9)
            binding = filter_binding(ticket, self.filter_pin, self.case)
            witness = record["filter_observation"] = dict(binding=binding)
        guarded = change and self.case in transitions.CASES
        if guarded:
            end = int(self.end * 1e9)
            key = digest(encode([record["request"], p["run"], p["case"], p["role"],
                                 p["boot"], p["namespace"], secrets.token_hex(16)]))
        with channel() as pair:
            parent, child = pair
            supervisor = os.getpid()
            pid = os.fork()
            if pid == 0:
                evidence = {}
                try:
                    parent.close()
                    restrict(p)
                    require(ctypes.CDLL(None).prctl(1, 9, 0, 0, 0) == 0 and os.getppid() == supervisor, "fixtures.supervisor")
                    require(time.monotonic() < self.end)

                    def barrier():
                        if self.case == "B5.churn":
                            return churn_exchange(child)
                        child.send(b"change")
                        require(child.recv(8) == b"held", "fixtures.barrier-ack")

                    if guarded:
                        barrier = transitions.Pause(child, key, end)
                        barrier.exchange("ready", [])
                    if ticket:
                        filter_pause(child, "before", end)
                    if mapped:
                        sample = mapping.thread_sample(mapped)
                    result = observe(p, self.path, barrier if change else None, self.end, self.reference, evidence)
                    if mapped:
                        result["thread_samples"] = [sample, mapping.thread_sample(mapped)]
                    if ticket:
                        filter_pause(child, "after", end)
                    if self.case == "B5.churn":
                        churn_quiet(child)
                    child.send(json.dumps(result).encode())
                    os._exit(0)
                except BaseException as exc:
                    evidence["checkpoint"] = checkpoint(exc, "observer.exception")
                    try:
                        child.send(json.dumps(evidence).encode())
                    finally:
                        os._exit(2 if isinstance(exc, Failed) else 3)
            child.close()
            if guarded:
                raw, status = transitions.supervise(self, p, parent, key, end, record, pid)
            elif ticket:
                raw, status = filter_exchange(parent, pid, p, witness, end)
            else:
                parent.settimeout(max(0.001, self.end - time.monotonic()))
                raw = parent.recv(65537)
                if raw == b"change":
                    require(change)
                    try:
                        self.transition()
                    finally:
                        if self.case == "F1.allocation" and hasattr(self, "allocation"):
                            record["allocation"] = self.allocation
                    record["barrier"] = ["W0", "change", "held"]
                    parent.send(b"held")
                    raw = parent.recv(65537)
                _, status = os.waitpid(pid, 0)
            if raw and raw != b"change":
                record["observations"] = json.loads(raw, object_pairs_hook=unique if ticket or mapped or guarded else None)
            record["child_exit"] = os.waitstatus_to_exitcode(status)
            code = record.get("observations", {}).get("checkpoint", "observer.exit")
            check(os.waitstatus_to_exitcode(status) != 2, code)
            require(status == 0 and 0 < len(raw) <= 65536, code)
            if mapped:
                record["mount_evidence"].append(mapping.capture(mapped))
                record["observer_pid"] = pid
                mapping.reconcile(mapped, record, pid)
            if self.case.startswith("B2."):
                verify_b2(p, record)
            if self.case in READ_ONLY_CASES:
                verify_e3(p, record)
            if self.case in ("G2.invalid", "G3.wrong"):
                verify_mismatch(p, record)
            if self.case in ("D1.profile", "D1.mismatch"):
                verify_profile(p, record["observations"])
            check(not change or self.bound, "fixtures.barrier-missing")
            if self.case == "F2.object":
                raw = record["observations"]["walks"][1][-1]
                check((raw[3], raw[4], *raw[:3]) == self.objects["replacement"], "object.observed")
            if self.case == "G4.prefix":
                verify_prefix(p, record, pending=True)
            if change:
                record["barrier"].append("W1-finalized")
            if self.case == "F1.allocation":
                verify_allocation(p, record)
            if self.case == "B5.churn":
                check(visible(self.other) == self.stack[-1][1], "churn.final-held")
                verify_churn(p, record)

    def restore(self):
        try:
            self.restore_owned()
        finally:
            if self.replacement is not None:
                self.replacement.close()

    def restore_owned(self):
        check(identity(A)[:2] == self.before[A][:2] and identity(B)[:2] == self.before[B][:2], "fixtures.cleanup-source")
        if self.case.endswith("super-ro"):
            self.superblock("rw")
        self.unmount_owned()
        self.restore_objects()

    def unmount_owned(self):
        while self.stack:
            path, current, previous = self.stack[-1]
            if self.case in transitions.MOUNTS:
                transitions.cleanup_layer(self)
            check(path.resolve(strict=True) == path and visible(path) == current, "mount.before-unmount")
            tool(self.end, "umount", "-n", path)
            exposed = visible(path)
            self.layers[len(self.stack)-1]["exposed"] = exposed
            check(exposed == previous, "mount.after-unmount")
            self.stack.pop()
        check(self.layout == Path("/proc/self/mountinfo").read_bytes(), "mount.final-layout")
        if self.case in transitions.CASES:
            _, restored = transitions.reopen(map(Path, self.fallback_pins))
            check(transitions.pins(restored) == self.fallback_pins, "mount.fallback-pins")

    def restore_objects(self):
        if self.case == "F2.object":
            check(self.replacement is not None, "object.unidentified")
            self.replacement.reverse()
        elif self.fallback is not None:
            check(identity(self.path)[:2] == self.fallback[:2], "fixtures.fallback")
            self.mode(self.path, 0, 0, 0o755)
            check(identity(self.path) == self.fallback, "object.restored")
        for path, previous in self.changed.items():
            check(identity(path)[:2] == previous[:2], "fixtures.scratch-root")
            if self.case.startswith("C4."):
                tool(self.end, "setfacl", "-b", path)
            self.mode(path, previous[3], previous[4], stat.S_IMODE(previous[2]))
        for path, key in reversed(self.created):
            check(path.parent.resolve(strict=True) == path.parent and identity(path)[:2] == key, "fixtures.created-object")
            if stat.S_ISDIR(path.lstat().st_mode):
                path.rmdir()
            else:
                path.unlink()
        check(all(identity(x) == item for x, item in self.before.items()), "fixtures.final-layout")

    def cleanup(self, p, end, record):
        self.restore()
        validate(p)
        stable = Fixture()
        details = record["control"] = {"observations": {}}
        stable.prepare(p, end, details, stable=True)
        if self.filter_ticket:
            stable.filter_pin = self.filter_pin
        stable.observe(dict(p, case="C1.valid"), end, details)
        stable.restore()
        validate(p)
        check(len(os.listdir("/proc/self/fd")) == self.descriptors, "fixtures.descriptors")
        check(Path("/proc/thread-self/children").read_text() == self.children, "fixtures.children")
        record["stable"] = details["observations"]["state"]
        if self.filter_ticket:
            verify_filters(p, self.filter_pin, record)


@contextmanager
def channel():
    a, b = socket.socketpair(type=socket.SOCK_SEQPACKET)
    with a, b:
        yield a, b
