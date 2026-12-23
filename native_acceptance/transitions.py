"""Private-namespace P transitions. The fixture supervisor owns all mutations.

The existing fork-local channel carries fd numbers without passing rights. The parent
independently resolves them in the stopped-at-barrier child's procfs view.
"""
from contextlib import ExitStack
import ctypes
import json
import math
import os
from pathlib import Path
from select import select
import socket
import struct
import time

from . import translated as kernel
from .boundary import decode, encode, process, receive, remaining, send
from .contract import ROOT, check, digest, require, unique
from .observe import Trace

A, B = ROOT / "a", ROOT / "b"
COVER = {"F2.mount", "G4.prefix"}
RESTRICT = {"F2.restriction", "G3.disputed"}
MOUNTS = COVER | RESTRICT
CASES = MOUNTS | {"F2.object"}


class Pause:
    def __init__(self, sock, key, end):
        self.sock, self.key, self.end = sock, key, end

    def exchange(self, phase, handles):
        send(self.sock, dict(key=self.key, phase=phase, handles=handles), self.end)
        require(receive(self.sock, self.end) == dict(key=self.key, resume=phase),
                "transition.ack")


class WindowTrace(Trace):
    def __init__(self, path, pause):
        self.pause = pause
        self.handles = [[], []]
        self.finalized = False
        super().__init__(path, self.change)

    def open_path(self, name, parent):
        fd = super().open_path(name, parent)
        self.handles[len(self.walks)-1].append(fd)
        return fd

    def open_readable(self, fd):
        readable = super().open_readable(fd)
        self.handles[len(self.walks)-1].append(readable)
        return readable

    def change(self):
        require(len(self.walks) == 1 and set(self.handles[0]) <= self.live,
                "transition.first")
        self.pause.exchange("change", self.handles[:1])

    def credentials(self, expected):
        result = super().credentials(expected)
        # The final credential sample follows W1 identity and the recheck
        # of the original readable handle, before either walk closes.
        if len(self.walks) == 2:
            require(not self.finalized and all(set(h) <= self.live for h in self.handles),
                    "transition.last")
            self.pause.exchange("final", self.handles)
            self.finalized = True
        return result


def table():
    lines = kernel.bounded_text(Path("/proc/self/mountinfo"), 1 << 20).splitlines()
    rows = {}
    for line in lines:
        fields = line.split()
        require(len(fields) >= 10 and int(fields[0]) not in rows, "transition.mountinfo")
        rows[int(fields[0])] = line
    return rows


def row_for(rows, path, obj, parent, disk, ro=False):
    dev, ino, mode, uid, gid, mount = obj
    mid = mount[1]
    require(mid in rows and len(rows[mid]) < 1024, "transition.row")
    fields = rows[mid].split()
    source = "/dev/" + disk["node"] + ("3" if path == Path("/") else "1")
    flags = fields[5].split(",")
    require(len(fields) == 10 and fields[2:5] == [disk["device"], "/", str(path)]
            and fields[6:9] == ["-", "ext4", source] and fields[9].split(",")[0] == "rw"
            and dev == disk["device"] and ino == 2 and "idmapped" not in flags
            and flags[0] == ("ro" if ro else "rw") and bool(mount[2] & 1) == ro,
            "transition.association")
    if parent is not None:
        require(int(fields[1]) == parent and mount[2] & 14 == 14
                and {"nosuid", "nodev", "noexec"} <= set(flags), "transition.attachment")
    return (len(path.parts), mid, int(fields[1]), dev, "/", "ext4")


def identity(obj):
    return tuple(projection(obj)[3:5] + obj[2:5])


def projection(obj):
    dev, ino, mode, uid, gid, mount = obj
    return [mode, uid, gid, os.makedev(*map(int, dev.split(":"))), ino, mount[1]]


def layer(row, obj):
    d = projection(obj)
    return row, d[3], d[4]


def pins(objects):
    return {str(path): obj[5][0] for path, obj in objects.items()}


def establish(f, p, record):
    # Carry values across fork. The setup descriptors must never reach the observer.
    paths = [*f.path.parents, f.path, f.other, A, B]
    rows, objects = reopen(paths)
    root = objects[Path("/")]
    row_for(rows, Path("/"), root, None, p["system"])
    for k, role in ((A, "a"), (B, "b")):
        row_for(rows, k, objects[k], root[5][1], p[role])
    require(sorted(rows.values()) == sorted(f.layout.decode("ascii").splitlines())
            and identity(objects[f.path]) == f.fallback
            and all(identity(objects[k]) == v for k, v in f.before.items())
            and all(identity(objects[k])[:2] == v for k, v in f.created)
            and all(objects[k][5] == root[5] for k in paths if k not in (A, B))
            and len(set(pins(objects).values())) == 3, "transition.establish")
    f.fallback_pins = record["fallback_mounts"] = pins(objects)
    f.mount_pins = record["fixture_mounts"] = f.fallback_pins.copy()


def validate_initial(f, p, rows, objects, *, setup=False):
    require(pins(objects) == f.mount_pins, "transition.established-mounts")
    root = objects[Path("/")]
    parent = root[5][1]
    selected = [row_for(rows, Path("/"), root, None, p["system"])]
    for path, key in ((A, "a"), (B, "b")):
        obj = objects[path]
        selected.append(row_for(rows, path, obj, parent, p[key]))
        require(tuple(projection(obj)[3:5]) == f.before[path][:2], "transition.source")
    leaf = objects[f.path]
    for path in (*f.path.parents, f.other):
        obj = objects[path]
        require(obj[5] == root[5] and obj[3:5] == [0, 0], "transition.ancestor")
        if not setup and f.case == "G4.prefix" and path == f.parent:
            require(obj[2] == 0o40775, "transition.prefix")
        else:
            require(not obj[2] & 0o022, "transition.ancestor-mode")
    for path, key in f.created:
        if path != f.path:
            require(tuple(projection(objects[path])[3:5]) == key, "transition.created")
    require(tuple(projection(objects[ROOT])[3:5]) == f.before[ROOT][:2]
            and identity(objects[B]) == f.before[B]
            and f.created[-1] == (f.path, f.fallback[:2]), "transition.fixture")
    require(leaf[2:5] == [0o40700, p["uid"], p["gid"]], "transition.leaf")
    if f.case == "F2.object":
        require(not f.stack and leaf[5] == root[5] and
                identity(leaf) == f.objects["prepared"] and
                not os.path.lexists(f.other / "initial"), "transition.object")
    else:
        row = row_for(rows, f.path, leaf, parent, p["a"])
        selected.append(row)
        require(len(f.stack) == len(f.layers) == 1 and f.stack[0][0] == f.path
                and f.stack[0][1] == f.layers[0]["mounted"] == layer(row, leaf)
                and f.stack[0][2] == f.layers[0]["covered"] ==
                (selected[0], *f.fallback[:2]) and leaf[:5] == objects[A][:5]
                and leaf[5][2:] == objects[A][5][2:]
                and rows[row[1]].split()[5:] == rows[objects[A][5][1]].split()[5:],
                "transition.owned")
    require(len({objects[path][5][0] for path in (Path("/"), A, B, *(
        [f.path] if f.case in MOUNTS else []))}) == len(selected), "transition.unique")
    # The setup snapshot predates the A bind. No other row may drift.
    expected = f.layout.decode("ascii").splitlines()
    extra = [] if f.case == "F2.object" else [rows[leaf[5][1]]]
    require(sorted(rows.values()) == sorted(expected + extra), "transition.layout")


def validate_delta(case, path, p, old, new, before, after):
    base = before[path]
    current = after[path]
    require(before.keys() == after.keys() and all(before[k] == after[k]
            for k in before if k != path), "transition.ancestor-drift")
    if case == "F2.object":
        require(old == new and base[0] == current[0] and base[1] != current[1]
                and base[2:] == current[2:], "transition.replacement")
    elif case in COVER:
        upper = row_for(new, path, current, base[5][1], p["b"])
        require(current[:5] == before[B][:5] and current[5][2:] == before[B][5][2:]
                and new[upper[1]].split()[5:] == old[before[B][5][1]].split()[5:]
                and current[5][0] not in
                {v[5][0] for v in before.values()} and new.keys() - old.keys() == {upper[1]}
                and all(new.get(k) == v for k, v in old.items()), "transition.cover")
    else:
        require(case in RESTRICT, "transition.case")
        mid = base[5][1]
        row_for(new, path, current, before[Path("/")][5][1], p["a"], ro=True)
        expected = old[mid].split()
        expected[5] = "ro" + expected[5][2:]
        changed = list(base[5])
        changed[2] |= 1
        require(current == base[:5] + [changed] and new == {**old, mid: " ".join(expected)},
                "transition.restriction")


def syscall(number, *args):
    # Linux arm64 ABI. No pathname fallback when the interface is unavailable.
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    rc = libc.syscall(number, *args)
    if rc < 0:
        raise OSError(ctypes.get_errno(), "transition mount operation")
    return rc


def detached_id(fd):
    # statmount needs an attached mount. statx can identify the detached copy.
    data = ctypes.create_string_buffer(256)
    kernel.must(kernel.libc.statx(fd, b"", 0x1000, 0x4100, data))
    mid = struct.unpack_from("<Q", data, 144)[0]
    require(struct.unpack_from("<I", data)[0] & 0x4100 == 0x4100 and mid > 0
            and struct.unpack_from("<Q", data, 32)[0] == os.fstat(fd).st_ino,
            "transition.detached")
    return mid


def attach(source, target, recheck):
    # OPEN_TREE_CLONE | AT_EMPTY_PATH, MOVE_MOUNT_{F,T}_EMPTY_PATH.
    clone = syscall(428, source, b"", 0x1000 | os.O_CLOEXEC | 1)
    try:
        mid = detached_id(clone)
        recheck()
        syscall(429, clone, b"", target, b"", 0x04 | 0x40)
        return mid
    finally:
        os.close(clone)


def mutate(case, source, target, recheck):
    if case in COVER:
        return attach(source, target, recheck)
    require(case in RESTRICT, "transition.operation")
    attrs = struct.pack("=QQQQ", 1, 0, 0, 0)  # MOUNT_ATTR_RDONLY only
    recheck()
    syscall(442, target, b"", 0x1000, attrs, len(attrs))


def platform_gate():
    require(os.uname().machine == "aarch64" and os.uname().release == kernel.KERNEL,
            "transition.kernel")


def prepare_mount(f, p):
    """Acquire the initial A layer on the recorded empty system-disk leaf."""
    require(f.case in MOUNTS and not f.stack and not f.layers, "transition.setup-stack")
    with ExitStack() as stack:
        anchors = {k: kernel.anchor(stack, k) for k in
                   (*f.path.parents, f.path, f.other, A, B)}
        layout, original = sample(anchors)
        root = original[Path("/")]
        row = row_for(layout, Path("/"), root, None, p["system"])
        require(pins(original) == f.fallback_pins
                and sorted(layout.values()) == sorted(f.layout.decode("ascii").splitlines())
                and identity(original[f.path]) == f.fallback
                and all(identity(original[k]) == v for k, v in f.before.items())
                and all(identity(original[k])[:2] == v and original[k][5] == root[5]
                        for k, v in f.created), "transition.setup-source")
        for k, role in ((A, "a"), (B, "b")):
            row_for(layout, k, original[k], row[1], p[role])
        fd = os.open(".", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC, dir_fd=anchors[A])
        stack.callback(os.close, fd)

        def current(expected):
            require(kernel.obj(fd) == expected[A] and
                    sample(anchors) == (layout, expected) == reopen(anchors)
                    and time.monotonic() < f.end, "transition.setup-drift")

        current(original)
        f.changed[A] = f.before[A]
        os.fchown(fd, f.uid, f.gid)
        os.fchmod(fd, 0o700)
        prepared = dict(original)
        prepared[A] = original[A][:2] + [0o40700, f.uid, f.gid, original[A][5]]
        current(prepared)
        mid = attach(anchors[A], anchors[f.path], lambda: current(prepared))
        require(mid not in f.fallback_pins.values(), "transition.fresh-bind")
        f.mount_pins[str(f.path)] = mid
        f.own_mount(f.path, layer(row, original[f.path]))
        new, visible = reopen(anchors)
        # G4's deliberate prefix mode is applied by prepare after this step.
        validate_initial(f, p, new, visible, setup=True)


def sample(fds):
    before = table()
    objects = {k: kernel.obj(fd) for k, fd in fds.items()}
    require(objects == {k: kernel.obj(fd) for k, fd in fds.items()} and before == table(),
            "transition.sample-drift")
    return before, objects


def reopen(paths):
    with ExitStack() as stack:
        return sample({path: kernel.anchor(stack, path) for path in paths})


def journal(rows, objects):
    return dict(layout=digest(encode(sorted(rows.values()))),
                rows=[rows[mid] for mid in sorted({obj[5][1] for obj in objects.values()})],
                objects={str(k):v for k,v in objects.items()})


def subject(p, parent, child):
    task = kernel.capture_subject(tuple(child[:2]), process, self_view=False)
    require(process(os.getpid()) == parent and task["parent_pid"] == parent[0]
            and child[2] == parent[2] == task["mount_namespace"] == p["namespace"]
            and task["pid_namespace"] == os.stat("/proc/self/ns/pid").st_ino
            and task["user_namespace"] == p["user_namespace"]
            and kernel.BOOT.read_text().strip() == p["boot"], "transition.process")
    for kind in ("uid", "gid"):
        require(list(task[kind+"_ids"]) == [p[kind]] * 4
                and digest(task[kind+"_map"].encode()) == p[kind+"_map"],
                "transition.credentials")
    return task


def held_fd(pid, fd, readable):
    proc = Path("/proc") / str(pid)
    require(type(fd) is int and 2 < fd < 1024, "transition.fd")
    fields = unique([line.split(":", 1) for line in
                     kernel.bounded_text(proc/"fdinfo"/str(fd), 4096).splitlines()])
    flags = int(fields["flags"], 8)
    require(flags & (os.O_PATH | os.O_ACCMODE) == (os.O_RDONLY if readable else os.O_PATH),
            "transition.fd-kind")
    handle = os.open(proc/"fd"/str(fd), os.O_PATH | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        result = kernel.obj(handle)
        require(result[5][1] == int(fields["mnt_id"]) and result[1] == int(fields["ino"]),
                "transition.fdinfo")
        return result
    finally:
        os.close(handle)


def confirm_walks(pid, handles, samples, paths, readable):
    expected = paths + ([paths[-1]] if readable else [])
    require(type(handles) is list and len(handles) == len(samples)
            and all(type(group) is list and len(group) == len(expected) for group in handles),
            "transition.coverage")
    ids = [fd for group in handles for fd in group]
    require(all(type(fd) is int for fd in ids) and len(set(ids)) == len(ids), "transition.alias")
    for group, objects in zip(handles, samples, strict=True):
        for index, (fd, path) in enumerate(zip(group, expected, strict=True)):
            require(held_fd(pid, fd, index == len(paths)) == objects[path],
                    "transition.descriptor")


class EarlyResult(Exception):
    pass


def result_frame(sock, end):
    sock.settimeout(remaining(end))
    raw, anc, flags, _ = sock.recvmsg(65536, 0)
    require(raw and not anc and not flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC),
            "transition.result")
    return raw


def expect_event(sock, key, phase, end):
    raw = result_frame(sock, end)
    value = json.loads(raw, object_pairs_hook=unique)
    if type(value) is dict and "checkpoint" in value and "key" not in value:
        raise EarlyResult(raw)
    packet = decode(raw)
    require(set(packet) == {"key", "phase", "handles"} and packet["key"] == key
            and packet["phase"] == phase, "transition.sequence")
    return packet["handles"]


def quiet(sock):
    # Queued input or EOF contradicts an observer waiting for this grant.
    require(not select([sock], [], [], 0)[0], "transition.unexpected-input")


def move_exclusive(src, name, dst, target):
    # Linux renameat2(RENAME_NOREPLACE). Never overwrite a parking or return name.
    kernel.must(kernel.libc.renameat2(src, os.fsencode(name), dst, os.fsencode(target), 1))


class Replacement(ExitStack):
    """Parent-only, after fork. Hold both objects and both parents through reversal."""

    def __init__(self, f):
        super().__init__()
        self.f = f

    def pin(self, name, parent=None):
        fd = os.open(name, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
                     dir_fd=parent)
        self.callback(os.close, fd)
        return fd

    def match(self, fd, path, expected, code):
        obj = kernel.obj(fd)
        with ExitStack() as stack:
            current = kernel.obj(kernel.anchor(stack, path))
        check(obj == current and identity(obj) == expected and
              obj[5][0] == self.f.mount_pins[str(self.f.path)] and not os.listdir(fd), code)
        return obj

    def parents(self):
        f = self.f
        for path, fd in ((f.parent, self.parent), (f.other, self.other)):
            with ExitStack() as stack:
                obj = kernel.obj(fd)
                check(obj == kernel.obj(kernel.anchor(stack, path))
                      and obj[5][0] == f.mount_pins[str(path)]
                      and identity(obj) == (*dict(f.created)[path], 0o40755, 0, 0),
                      "object.parent")
        require(time.monotonic() < f.end, "object.deadline")

    def parked(self):
        self.parents()
        self.match(self.original, self.f.other/"initial", self.f.objects["prepared"], "object.parked")

    def change(self, recheck):
        f = self.f
        self.parent = self.pin(f.parent)
        self.other = self.pin(f.other)
        self.original = self.pin("leaf", self.parent)
        self.parents()
        self.match(self.original, f.path, f.objects["prepared"], "object.prepared")
        recheck()
        move_exclusive(self.parent, "leaf", self.other, "initial")
        self.parked()
        os.mkdir("leaf", 0o700, dir_fd=self.parent)
        # No pathname chmod between creation and the independent descriptor comparison.
        made = os.stat("leaf", dir_fd=self.parent, follow_symlinks=False)
        created = (made.st_dev, made.st_ino)
        f.remember(f.path)
        check(f.created[-1] == (f.path, created), "object.created")
        self.new = self.pin("leaf", self.parent)
        self.parked()
        check(created != f.fallback[:2], "object.reuse")
        f.objects["created"] = self.match(self.new, f.path, (*created, 0o40700, 0, 0),
                                          "object.created")
        os.fchown(self.new, f.uid, f.gid)
        replacement = (*created, 0o40700, f.uid, f.gid)
        f.objects["owned"] = self.match(self.new, f.path, replacement, "object.replacement")
        f.objects["replacement"] = replacement

    def verify(self):
        self.parked()
        f = self.f
        check(f.created[-1] == (f.path, f.objects["replacement"][:2]) and
              self.match(self.new, f.path, f.objects["replacement"], "object.remove")
              == f.objects["owned"], "object.remove")

    def reverse(self):
        f = self.f
        self.verify()
        os.rmdir("leaf", dir_fd=self.parent)
        f.created.pop()
        self.parked()
        move_exclusive(self.other, "initial", self.parent, "leaf")
        self.parents()
        self.match(self.original, f.path, f.objects["prepared"], "object.returned")
        os.fchown(self.original, 0, 0)
        self.match(self.original, f.path, (*f.fallback[:2], 0o40700, 0, 0), "object.owner")
        os.fchmod(self.original, 0o755)
        f.objects["restored"] = identity(self.match(self.original, f.path, f.fallback,
                                                    "object.restored"))


def change_mount(f, anchors, verify):
    verify()
    previous = f.stack[-1][1]
    f.cover_id = mutate(f.case, anchors[B], anchors[f.path], verify)
    if f.case in COVER:
        f.own_mount(f.path, previous)


def prove(f, p, sock, key, end, record, pid, stack):
    """Fixture parent only. Keep anchors after fork until the child has exited."""
    platform_gate()
    parent = process(os.getpid())
    require(p["case"] == f.case and p["run"] == f.run_id and
            f.path == ROOT / f.run_id / "parent" / "leaf" and
            f.other == f.path.parent.parent / "other", "transition.fixture-path")
    require(expect_event(sock, key, "ready", end) == [], "transition.ready")
    child = process(pid)
    proof = record["transition"] = dict(request=record["request"], run=p["run"],
        boot=p["boot"], case=p["case"], role=p["role"], parent=parent, child=child,
        key=key, events=[])
    task = proof["task"] = subject(p, parent, child)
    paths = [*reversed(f.path.parents), f.path]
    readable = f.case != "G4.prefix"
    walked = paths if readable else paths[:-1]
    anchors = {k: kernel.anchor(stack, k) for k in (*paths, f.other, A, B)}
    old, before = sample(anchors)
    validate_initial(f, p, old, before)
    proof["initial"] = journal(old, before)
    proof["established"] = f.mount_pins

    def live():
        require(subject(p, parent, child) == task, "transition.task-drift")
        remaining(end)

    def resume(phase):
        live()
        quiet(sock)
        proof["events"].append([phase, time.monotonic_ns()])
        send(sock, dict(key=key, resume=phase), end)

    def unchanged():
        live()
        validate_initial(f, p, old, before)
        require(sample(anchors) == (old, before) == reopen(anchors), "transition.substitution")
        quiet(sock)
        remaining(end)

    unchanged()
    resume("ready")
    first = expect_event(sock, key, "change", end)
    confirm_walks(pid, first, [before], walked, readable)
    proof["W0"] = first
    proof["events"].append(["W0-verified", time.monotonic_ns()])
    record["barrier"] = ["W0", "change"]

    def authorize():
        confirm_walks(pid, first, [before], walked, readable)
        unchanged()

    authorize()
    proof["events"].append(["authorized", time.monotonic_ns()])
    f.transition(anchors, authorize)
    new, after = reopen(anchors)
    if f.case in MOUNTS:
        check(old != new, "fixtures.mount-change")
        if f.case in RESTRICT and before[f.path][5][1] == after[f.path][5][1]:
            check(after[f.path][5][2] & 1, "fixtures.readonly")
    validate_delta(f.case, f.path, p, old, new, before, after)
    if f.case in COVER:
        proof["cover_id"] = f.cover_id
        require(after[f.path][5][0] == f.cover_id, "transition.detached-cover")
    changed_fd = kernel.anchor(stack, f.path)
    if f.case == "F2.object":
        require(identity(after[f.path])
                == f.objects["replacement"], "transition.replacement-owner")
    proof["held"] = journal(new, after)
    proof["delta"] = {"removed": sorted(set(old.values()) - set(new.values())),
                      "added": sorted(set(new.values()) - set(old.values()))}
    pinned = dict(before)
    if f.case in RESTRICT:
        pinned[f.path] = after[f.path]

    def still_held():
        require(kernel.obj(changed_fd) == after[f.path]
                and sample(anchors) == (new, pinned) and reopen(anchors) == (new, after),
                "transition.held-drift")
        if f.case == "F2.object":
            f.replacement.verify()
            require(reopen([f.other/"initial"])[1][f.other/"initial"] == before[f.path],
                    "transition.parked")
        if f.case in MOUNTS:
            top = f.stack[-1]
            visible = layer(row_for(new, f.path, after[f.path],
                                  before[f.path][5][1] if f.case in COVER else before[Path("/")][5][1],
                                  p["b" if f.case in COVER else "a"], f.case in RESTRICT), after[f.path])
            require(top[0] == f.path and top[1] == visible, "transition.held-layer")

    still_held()
    confirm_walks(pid, first, [pinned], walked, readable)
    record["barrier"].append("held")
    resume("change")
    both = expect_event(sock, key, "final", end)
    require(type(both) is list and both[:1] == first, "transition.first-drift")
    confirm_walks(pid, both, [pinned, after], walked, readable)
    still_held()
    proof["W1"] = both[1]
    proof["final"] = journal(*reopen(anchors))
    require(proof["final"] == proof["held"], "transition.final")
    if f.case in MOUNTS:
        f.transition_layout = (new, after, old, before)
    resume("final")
    return still_held, [[projection(view[k]) for k in walked] for view in (before, after)], [
        relevant(rows, f.path) for rows in (old, new)]


def relevant(rows, path):
    result = []
    for mid, line in rows.items():
        fields = line.split()
        point = Path(fields[4])
        if point == path or point in path.parents:
            result.append([len(point.parts), mid, int(fields[1]), fields[2], fields[3],
                           fields[-3], fields[5].split(",")[0], fields[-1].split(",")[0]])
    return sorted(result)


FIELDS = set("""access after assessment before checks conversions cycles descriptors_threads
endian exhaustion floors indices iteration kernel libc maps maximum_seconds namespace peak
python readiness retry rss sample_errors state tid uuid walks widths""".split())


def ints(values, n):
    return type(values) is list and len(values) == n and all(type(v) is int for v in values)


def assessment(obs, p, task, walks):
    """Validate completion first. Only a complete report can prove a contradiction."""
    from uci_monitor.deployment import Check, Readiness, Reason, Report, Retry
    from uci_monitor.linux_storage import ObservationState
    case = p["case"]
    prefix = case == "G4.prefix"
    fields = FIELDS.copy()
    if case != "G3.disputed":
        fields.add("capacity")
    if prefix:
        fields.add("ancestors")
    require(type(obs) is dict and set(obs) == fields and None not in obs.values(), "transition.incomplete")
    for key in ("checks", "access", "uuid", "walks", "conversions", "before", "after",
                "libc", "sample_errors", "exhaustion"):
        require(type(obs[key]) is list, "transition.structure")
    summary = obs["assessment"]
    require(type(summary) is dict and set(summary) == {"withheld", "samples", "findings"}
            and type(summary["withheld"]) is bool and type(summary["samples"]) is int
            and type(summary["findings"]) is int and summary["findings"] == len(obs["checks"]) > 0,
            "transition.assessment")
    try:
        findings = []
        for text in obs["checks"]:
            name, value = text.split(": ")
            ready, retry = value.split(", retry=")
            findings.append(Check(Reason(name), Readiness(ready), Retry(retry)))
        report = Report(tuple(findings))
        state = ObservationState(obs["state"])
        readiness, retry = Readiness(obs["readiness"]), Retry(obs["retry"])
    except (AttributeError, TypeError, ValueError):
        require(False, "transition.invalid-report")
    require(ints([obs["tid"], obs["cycles"], obs["iteration"], obs["peak"]], 4)
            and obs["iteration"] == obs["cycles"] == 1 and 0 < obs["peak"] <= 67
            and ints(obs["descriptors_threads"], 2) and obs["descriptors_threads"][0] > 0
            and obs["descriptors_threads"][1] == 1 and ints(obs["rss"], 1) and obs["rss"][0] > 0
            and type(obs["maximum_seconds"]) in (float, int) and math.isfinite(obs["maximum_seconds"])
            and 0 <= obs["maximum_seconds"] < p["deadline"]
            and not obs["exhaustion"] and not obs["sample_errors"]
            and ints(obs["floors"], 2) and obs["floors"] == [1, 1]
            and ints(obs["widths"], 3) and obs["widths"] == [8, 8, 4] and obs["endian"] == "little"
            and obs["kernel"] == kernel.KERNEL and type(obs["python"]) is str and obs["python"]
            and len(obs["libc"]) == 2 and all(type(v) is str for v in obs["libc"]),
            "transition.execution")
    require(type(obs["namespace"]) is dict and set(obs["namespace"]) == {"mnt", "user", "pid"}
            and all(type(v) is int for v in obs["namespace"].values())
            and type(obs["maps"]) is dict and set(obs["maps"]) == {"uid", "gid"}
            and all(type(v) is list and v and all(type(n) is str and n.isdecimal() for n in v)
                    for v in obs["maps"].values()), "transition.profile")
    length = len(walks[0])
    require(len(obs["walks"]) == 2 and all(type(w) is list and len(w) == length
            and all(ints(d, 6) for d in w) for w in obs["walks"])
            and len(obs["conversions"]) == (0 if prefix else 2)
            and all(type(v) is list and len(v) == 4 and ints(v[:2], 2) and
                    ints(v[2], 6) and ints(v[3], 6) for v in obs["conversions"])
            and all(obs[k] and all(type(row) is list and len(row) == 8 and ints(row[:3], 3)
                    and all(type(v) is str for v in row[3:]) for row in obs[k])
                    for k in ("before", "after")), "transition.walk-shape")
    if prefix:
        require(type(obs["ancestors"]) is list and len(obs["ancestors"]) == length and all(
            type(v) is dict and set(v) == {"path", "status", "object", "access"}
            and type(v["path"]) is type(v["status"]) is str and ints(v["object"], 6)
            for v in obs["ancestors"]), "transition.prefix-shape")
    samples = 0 if prefix else 1
    require(summary["samples"] == samples, "transition.sample-count")
    if "capacity" in fields:
        require(type(obs["capacity"]) is list and len(obs["capacity"]) == samples
                and all(ints(row, 7) for row in obs["capacity"]), "transition.samples")
    # No leaf query below the unsafe prefix. Stacked mountpoints suppress the second UUID.
    queries = 0 if prefix else 1 if case == "F2.mount" else 2
    require(len(obs["uuid"]) == queries and all(type(u) is list and len(u) == 4
            and ints(u[:3], 3) and type(u[3]) is str for u in obs["uuid"]), "transition.uuid")
    probes = [(i, m) for i in range(length-1) for m in (os.X_OK, os.W_OK)]
    if not prefix:
        probes.extend((length-1, m) for m in (os.X_OK, os.R_OK, os.W_OK))
    require(ints(obs["indices"], len(probes)) and len(obs["access"]) == len(probes)
            and all(ints(a, 3) and (a[1:] == [0, 0] or a[1] == -1 and 0 < a[2] <= 4095)
                    for a in obs["access"]), "transition.access")
    check(list(zip(obs["indices"], (a[0] for a in obs["access"]))) == probes,
          "transition.probes")
    source = "system" if case == "F2.object" else "a"
    check(obs["uuid"] == [[0, 17, 16, p[source]["uuid"]]] * queries, "transition.uuid-source")
    check(obs["maps"] == {k:task[k+"_map"].split() for k in ("uid", "gid")},
          "transition.maps")
    names = {v.reason.value for v in findings}
    check(state.value == "disputed" and summary["withheld"] and
          readiness == report.readiness != Readiness.READY and retry == report.retry and
          obs["checks"] == [v.diagnostic for v in report.checks] and
          "evidence_inconsistent" in names and ("ancestor_writable" in names) == prefix and
          not names.intersection({"filesystem_read_only", "acquisition_cleanup_failed",
                                  "storage_identity_valid", "capacity_valid", "directory_safety_valid"}),
          "transition.findings")


def reconcile(obs, walks, topology, task, pid, p):
    assessment(obs, p, task, walks)
    case = p["case"]
    require(all(len(obs[k]) == len(rows) for k, rows in zip(("before", "after"), topology)),
            "transition.topology-coverage")
    check(obs["walks"] == walks, "transition.walks")
    check([obs["before"], obs["after"]] == topology, "transition.topology")
    expected = [] if case == "G4.prefix" else [
        [i, len(w)-1, w[-1], w[-1]] for i, w in enumerate(walks, 1)]
    check(obs["conversions"] == expected, "transition.readable")
    check(obs["tid"] == pid and obs["namespace"] == dict(mnt=task["mount_namespace"],
          user=task["user_namespace"], pid=task["pid_namespace"]), "transition.observer")


def cleanup_layer(f):
    new, after, old, before = f.transition_layout
    expected = (old, before) if f.case in COVER and len(f.stack) == 1 else (new, after)
    check(reopen(after) == expected, "transition.before-release")


def supervise(f, p, sock, key, end, record, pid):
    status = None
    with ExitStack() as stack:
        try:
            try:
                held, walks, topology = prove(f, p, sock, key, end, record, pid, stack)
                raw = result_frame(sock, end)
            except EarlyResult as exc:
                held = None
                raw, = exc.args
            obs = json.loads(raw, object_pairs_hook=unique)
            require(type(obs) is dict, "transition.record")
            record["observations"] = obs
            if p["case"] == "G3.disputed" and "capacity" in obs:
                del obs["capacity"]
                require(False, "transition.discarded-sample")
            sock.settimeout(remaining(end))
            require(sock.recv(1) == b"", "transition.extra")
            _, status = os.waitpid(pid, 0)
            record["child_exit"] = os.waitstatus_to_exitcode(status)
            if status:
                require(record["child_exit"] in (2, 3) and
                        type(obs.get("checkpoint")) is str and obs["checkpoint"],
                        "transition.incomplete")
                return raw, status
            require(held is not None, "transition.early-success")
            held()
            remaining(end)
            proof = record["transition"]
            reconcile(obs, walks, topology, proof["task"], pid, p)
            proof["events"].append(["exit", time.monotonic_ns()])
            return raw, status
        finally:
            if status is None:
                sock.close()
                # No signal or retry. The runner's existing hard alarm bounds reap.
                _, status = os.waitpid(pid, 0)
                record["child_exit"] = os.waitstatus_to_exitcode(status)
