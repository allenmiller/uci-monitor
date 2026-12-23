"""Restricted observer. Instrument real operations without replacing their results."""
import ctypes
from dataclasses import astuple
import errno
import os
from pathlib import Path
import platform
import re
import resource
import stat
import struct
import sys
import threading
import time
from uuid import UUID

from .contract import check, require
from uci_monitor import linux_mounts, linux_storage
from uci_monitor.deployment import DeploymentPolicy, Role
from uci_monitor.directory_safety import ServiceIdentity
from uci_monitor.storage_assessment import assess_storage


def credentials(p):
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
    for name in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"):
        require(int(status[name], 16) == 0, "observe.capabilities")
    require(int(status["NoNewPrivs"]) == 1, "observe.privileges")
    for key in ("uid", "gid"):
        require(list(map(int, status[key.capitalize()].split())) == [p[key]] * 4, "observe.ids")
    require(os.getgroups() == [] and not status["Groups"].strip(), "observe.groups")
    require(os.stat("/proc/self/ns/mnt").st_ino == p["namespace"], "observe.namespace")
    require(int(Path(os.readlink("/proc/thread-self")).name) == threading.get_native_id(), "observe.tid")
    return {name: Path("/proc/self", name + "_map").read_text().split()
            for name in ("uid", "gid")}


def counts():
    return len(os.listdir("/proc/self/fd")), len(os.listdir("/proc/self/task"))


def mount(path):
    rows = []
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        f = line.split()
        point = Path(f[4].replace(r"\040", " "))
        if point == path or point in path.parents:
            rows.append((len(point.parts), int(f[0]), int(f[1]), f[2], f[3],
                         f[-3], f[5].split(",")[0], f[-1].split(",")[0]))
    return sorted(rows)


def counters(sample):
    return [sample.f_frsize, sample.f_blocks, sample.f_bfree, sample.f_bavail,
            sample.f_files, sample.f_ffree, sample.f_favail]


def mount_id(fd):
    mid, = [int(line.split()[1]) for line in
            Path(f"/proc/self/fdinfo/{fd}").read_text().splitlines()
            if line.startswith("mnt_id:")]
    return mid


def descriptor(fd):
    info = os.fstat(fd)
    return [info.st_mode, info.st_uid, info.st_gid, info.st_dev, info.st_ino, mount_id(fd)]


class Trace(linux_storage._Linux):
    def __init__(self, path, barrier, pressure=False):
        self.pressure = pressure
        self.exhaustion = []
        self.conversions = []
        self.access_indices = []
        self.indices = {}
        self.path = path
        self.barrier = barrier
        self.walks = []
        self.samples = []
        self.sample_errors = []
        self.uuid = []
        self.calls = []
        self.live = set()
        self.peak = 0

    def own(self, fd):
        self.live.add(fd)
        self.peak = max(self.peak, len(self.live))
        return fd

    def application_open(self, operation, *args):
        try:
            return self.own(operation(*args))
        except OSError as exc:
            if exc.errno == errno.EMFILE:
                self.exhaustion.append(operation.__name__)
            raise

    def open_source(self, path):
        return self.application_open(super().open_source, path)

    def close(self, fd):
        self.live.remove(fd)
        super().close(fd)

    def open_path(self, name, parent):
        if parent is None:
            if self.walks and self.barrier:
                self.barrier()
            self.walks.append([])
        fd = self.application_open(super().open_path, name, parent)
        if self.pressure:
            return fd
        try:
            self.indices[fd] = len(self.walks[-1])
            self.walks[-1].append(descriptor(fd))
            return fd
        except BaseException as exc:
            self.close(fd)
            if isinstance(exc, OSError):
                require(False, "trace.path-inspection")
            raise

    def open_readable(self, fd):
        other = self.application_open(super().open_readable, fd)
        if self.pressure:
            return other
        try:
            import fcntl
            pair = (len(self.walks), self.indices[fd], descriptor(fd), descriptor(other))
            self.conversions.append(pair)
            flags = fcntl.fcntl(other, fcntl.F_GETFL)
            check(other != fd and pair[2] == pair[3] and stat.S_ISDIR(pair[3][0])
                  and flags & (os.O_PATH | os.O_ACCMODE) == os.O_RDONLY,
                  "trace.readable-association")
            return other
        except BaseException as exc:
            self.close(other)
            if isinstance(exc, OSError):
                require(False, "trace.readable-inspection")
            raise

    def bind(self):
        call = super().bind()

        def probe(fd, mode):
            result, error = call(fd, mode)
            self.access_indices.append(self.indices.get(fd))
            self.calls.append([mode, result, error])
            return result, error
        return probe

    def get_uuid(self, fd, buffer):
        result = super().get_uuid(fd, buffer)
        os.fstat(fd)
        self.uuid.append([result, len(buffer), buffer[0], str(UUID(bytes=bytes(buffer[1:])))])
        return result

    def sample(self, fd):
        try:
            result = super().sample(fd)
        except OSError as exc:
            self.sample_errors.append(exc.errno)
            raise
        self.samples.append(counters(result))
        return result


class ChurnTrace(Trace):
    """Borrow the application's pinned paths only while their walk is live."""

    def __init__(self, path, barrier, ticket, facts):
        super().__init__(path, self.change)
        self.exchange = barrier
        self.ticket = ticket
        self.other = path.parent.parent / "other"
        self.handles = [[], []]
        self.profile = facts["maps"]
        self.events = []
        self.windows = facts["churn"] = dict(target=str(self.other), events=self.events)

    def open_path(self, name, parent):
        fd = super().open_path(name, parent)
        self.handles[len(self.walks) - 1].append(fd)
        return fd

    def snapshot(self, index):
        from .fixtures import visible
        p = self.ticket
        check(credentials(p) == self.profile, "churn.profile")
        fds = self.handles[index]
        pins = self.handles[0] + self.handles[1]
        check(len(fds) == len(self.path.parts) and len(set(pins)) == len(pins)
              and set(pins) <= self.live,
              "churn.pins")
        walk = [descriptor(fd) for fd in fds]
        check(walk == self.walks[index] == self.walks[0], "churn.objects")
        return dict(walk=walk, sibling=visible(self.other), uid=p["uid"], gid=p["gid"],
                    namespace=p["namespace"], tid=threading.get_native_id())

    def bind(self):
        # Only the application enters this hook. Preserve its original call log.
        check(len(self.walks) == 1 and not self.events, "churn.application-order")
        self.windows["W0"] = self.snapshot(0)
        self.events.append("W0")
        call = super().bind()

        def application(fd, mode):
            check(self.events == ["W0"] and fd in self.handles[0] and fd in self.live,
                  "churn.application-fd")
            return call(fd, mode)
        return application

    def change(self):
        check(self.events == ["W0"] and len(self.uuid) == 1, "churn.change-order")
        w0 = self.windows["W0"]
        check(w0 == self.snapshot(0), "churn.before-change")
        w0.update(origin="application", indices=list(self.access_indices), access=list(self.calls))
        self.events.append("change")
        self.exchange()
        self.events.append("held")

    def get_uuid(self, fd, buffer):
        check(fd in self.live and descriptor(fd) == self.walks[-1][-1], "churn.uuid-object")
        result = super().get_uuid(fd, buffer)
        if len(self.walks) == 2:
            # The final identity query runs with both walks pinned, after the ack.
            check(self.events == ["W0", "change", "held"] and len(self.uuid) == 2,
                  "churn.held-order")
            w1 = self.windows["W1"] = self.snapshot(1)
            check([descriptor(h) for h in self.handles[0]] == w1["walk"], "churn.primary")
            check(w1["sibling"][0][3] == self.ticket["b"]["device"], "churn.held-device")
            call = linux_storage._Linux.bind()
            access, indices = [], []
            for i, handle in enumerate(self.handles[1]):
                leaf = i == len(self.path.parts) - 1
                modes = (os.X_OK, os.R_OK, os.W_OK) if leaf else (os.X_OK, os.W_OK)
                for mode in modes:
                    indices.append(i)
                    access.append([mode, *call(handle, mode)])
            check(w1 == self.snapshot(1), "churn.during-probes")
            w1.update(origin="runner", indices=indices, access=access)
            self.events.append("W1")
            check(indices == self.access_indices and access == self.calls, "churn.access")
        return result


def compare_components(parts, walk, path, case):
    terminal = case.endswith((".missing", ".inaccessible"))
    expected = [*reversed(path.parents), path]
    if case in ("C1.owner", "C1.group", "C1.other", "C2.parent-file", "C2.parent-link"):
        expected.pop()
    check([part.path for part in parts] == expected, "walk.component-paths")
    if terminal:
        check(parts[-1].metadata is None and parts[-1].status.value == case.split(".")[1],
              "walk.obstruction")
        parts = parts[:-1]
    check(len(parts) == len(walk), "walk.count")
    for part, raw in zip(parts, walk, strict=True):
        meta = part.metadata
        check(part.status.value == "present" and meta is not None, "walk.present")
        check((meta.mode, meta.uid, meta.gid, meta.device, meta.inode, meta.mount_id)
              == (*raw[:3], (os.major(raw[3]), os.minor(raw[3])), *raw[4:]), "walk.identity")


def control(case, obs, trace):
    mode = {"A3.permit": 0o700, "A3.deny": 0o500, "D3.denied": 0o100}[case]
    leaf = trace.walks[0][-1]
    require(leaf[:3] == [stat.S_IFDIR | mode, obs.expected.uid, obs.expected.gid],
            "control.leaf-profile")
    index = len(trace.walks[0]) - 1
    check(trace.access_indices == [i for i in range(index) for _ in range(2)] + [index]*3,
          "control.probe-binding")
    def allow(mode):
        return [mode, 0, 0]

    def deny(mode):
        return [mode, -1, errno.EACCES]

    expected = [allow(os.X_OK), deny(os.W_OK)] * index
    expected += [allow(os.X_OK), deny(os.R_OK) if case == "D3.denied" else allow(os.R_OK),
                 allow(os.W_OK) if case == "A3.permit" else deny(os.W_OK)]
    check(trace.calls == expected, "control.probe-results")
    if case.startswith("A3."):
        check(obs.access is not None and len(obs.access.observations) == index + 1,
              "control.retained")
        sample = obs.access.observations[-1]
        check(sample.index == index and sample.search.value == sample.read.value == "allowed"
              and sample.write.value == ("allowed" if case == "A3.permit" else "denied"),
              "control.classification")


def evaluate(case, result, trace, facts):
    obs = result.observation
    report = result.report
    names = [x.reason.value for x in report.checks]
    facts.update(conversions=trace.conversions, exhaustion=trace.exhaustion,
                 indices=trace.access_indices, state=obs.state.value, checks=[c.diagnostic for c in report.checks],
                 readiness=report.readiness.value, retry=report.retry.value,
                 access=trace.calls, walks=trace.walks,
                 uuid=trace.uuid, peak=trace.peak, sample_errors=trace.sample_errors)
    if case not in ("G3.absent", "G3.disputed"):
        facts["capacity"] = trace.samples
    if case == "G3.wrong":
        check(result.evidence is not None and result.evidence.capacity.measurement is None
              and "storage_identity_valid" not in names and "filesystem_read_only" not in names,
              "mismatch.withheld")
        facts["assessed_capacity"] = result.evidence.capacity.acquisition.value
    if case in ("D1.profile", "D1.mismatch"):
        profile = obs.credentials
        check(profile is not None, "d1.credentials")
        facts["actual_identity"] = dict(uid=list(astuple(profile.uid)), gid=list(astuple(profile.gid)),
                                        supplementary_gids=list(profile.supplementary_gids))
    check(not trace.live and report.readiness.value != "ready", "observe.descriptors-or-ready")
    check(result.evidence is None or not result.evidence.directory.context_verified, "observe.context")
    check("acquisition_cleanup_failed" not in names, "observe.provider-cleanup")
    check(len(trace.samples) <= 1 and trace.peak <= 67, "observe.sample-budget")
    if case in ("F2.object", "F2.mount", "F2.restriction", "G3.disputed", "G4.prefix"):
        facts["assessment"] = dict(findings=len(report.checks), samples=len(trace.samples),
            withheld=result.evidence is None and
            obs.capacity is obs.access is obs.identity is obs.directory is None)
        check("filesystem_read_only" not in names, "observe.disputed-ro")
        check(obs.state.value == "disputed" and result.evidence is None
              and obs.capacity is obs.access is obs.identity is obs.directory is None
              and "evidence_inconsistent" in names, "observe.disputed-payload")
        if case != "G4.prefix":
            check(len(trace.samples) == 1, "transition.capacity")
        if case == "G4.prefix":
            check(obs.ancestors and "ancestor_writable" in names, "observe.prefix")
            facts["ancestors"] = []
            for part in obs.ancestors:
                meta = part.metadata
                check(meta is not None and part.access is None, "prefix.access")
                identity = [meta.mode, meta.uid, meta.gid, os.makedev(*meta.device),
                            meta.inode, meta.mount_id]
                facts["ancestors"].append(dict(path=str(part.path), status=part.status.value,
                                               access=part.access, object=identity))
        return
    if case == "B5.stack":
        check(len(trace.walks) == 2 and trace.walks[0] == trace.walks[1], "stack.repeat")
        check(obs.state.value in ("unavailable", "disputed") and result.evidence is None
              and len(trace.walks) == 2 and all(trace.walks), "observe.stack-association")
        return
    if case == "F4.pressure":
        require(trace.pressure and trace.exhaustion and not any(trace.walks) and not trace.conversions, "pressure.no-application-emfile")
        check(obs.state.value != "coherent" and "evidence_unavailable" in names, "pressure.fail-closed")
        return
    require(len(trace.walks) == 2 and obs.directory is not None, "observe.walks")
    check(trace.walks[0] == trace.walks[1], "observe.walk-drift")
    components = obs.directory.evidence.components
    compare_components(components, trace.walks[0], obs.policy.archive_directory, case)
    leaf = components[-1]
    if case.startswith("A2."):
        expected_pairs = []
        if case == "A2.directory":
            expected_pairs = [(n, len(w)-1, w[-1], w[-1]) for n, w in enumerate(trace.walks, 1)]
        check(trace.conversions == expected_pairs, "A2.conversion")
    if case in ("A3.permit", "A3.deny", "D3.denied"):
        control(case, obs, trace)

    facts["terminal"] = leaf.status.value
    if case.endswith((".missing", ".inaccessible")):
        check(leaf.status.value == case.split(".")[1], "observe.terminal")
        check(("directory_missing" in names) == case.endswith(".missing"), "observe.missing")
    if case.startswith(("A2.", "C2.")) and case.split(".")[1] not in ("missing", "inaccessible"):
        kind = ("link" if case.endswith("link") else "file" if case.endswith("file")
                else case.split(".")[1])
        check({"link": stat.S_ISLNK, "file": stat.S_ISREG, "fifo": stat.S_ISFIFO,
               "directory": stat.S_ISDIR}[kind](leaf.metadata.mode), "observe.type")
        check((leaf.path != obs.policy.archive_directory) == ("parent-" in case), "observe.depth")
    expected = {
        "B2.wrong-uuid": "uuid_mismatch", "B2.other-volume": "uuid_mismatch",
        "B2.wrong-type": "filesystem_type_mismatch", "B2.sub-bind": "mount_subdirectory",
        "C1.gid": "archive_group_mismatch", "C1.mode": "archive_mode_invalid",
        "C1.owner": "ancestor_owner_invalid", "C1.group": "ancestor_writable",
        "C1.other": "ancestor_writable", "C3.writable": "fallback_writable",
        "D1.mismatch": "service_identity_mismatch", "G2.invalid": "uuid_mismatch",
        "G3.wrong": "uuid_mismatch", "G1.untrusted": "access_unavailable",
        "G2.owner-low": "archive_owner_mismatch", "A5.filtered": "native_facility_unsupported",
    }
    if case in expected:
        check(expected[case] in names, "observe.finding")
        if case != "G1.untrusted":
            check(report.retry.value == "operator", "observe.retry")
    if case in ("B3.absent", "B4.intervening", "G3.absent", "D3.fallback", "D4.fallback") or case.startswith("C3."):
        check("mount_absent" in names and "storage_identity_valid" not in names, "observe.absence")
        check(report.retry.value == ("operator" if case in ("C3.writable", "C3.missing") else "automatic"), "observe.absence-retry")
        if case == "B4.intervening":
            check(result.evidence is None, "observe.fallback-bundle")
        if case == "C3.unreadable":
            check(leaf.metadata is not None and not trace.samples, "observe.fallback-readable")
    if case in ("C1.uid", "D3.denied"):
        check(leaf.metadata is not None and not trace.uuid and "storage_identity_valid" not in names, "observe.unreadable-identity")
        check(trace.calls[-2:] == [[os.R_OK, -1, errno.EACCES], [os.W_OK, -1, errno.EACCES]], "observe.leaf-denial")
    if case in ("C2.parent-link", "C2.leaf-link", "A2.link"):
        check("path_symlink" in names)
    if case in ("C2.parent-file", "C2.leaf-file", "A2.fifo"):
        check("path_not_directory" in names)
    if case in ("C1.group", "C1.other", "C1.owner"):
        check(leaf.path == obs.policy.archive_directory.parent)
    if case.startswith("C4."):
        expected_write = [os.W_OK, 0, 0] if case.endswith("allow") else [os.W_OK, -1, errno.EACCES]
        check(trace.calls[-3:] == [[os.X_OK, 0, 0], [os.R_OK, 0, 0], expected_write])
    if case in ("D3.fallback", "D4.fallback", "C3.protected"):
        check(trace.calls[-1] == [os.W_OK, -1, errno.EACCES])
    if case in ("C2.inaccessible", "C3.inaccessible"):
        check(trace.calls[-2] == [os.X_OK, -1, errno.EACCES])
    if case == "C3.writable":
        check(trace.calls[-1] == [os.W_OK, 0, 0])
    if case in ("D3.allowed", "D4.ancestor", "D4.fallback", "D3.fallback"):
        check([os.W_OK, -1, errno.EACCES] in trace.calls)
        check([os.X_OK, 0, 0] in trace.calls)
        if case == "D3.allowed":
            check(trace.calls[-3:] == [[mode, 0, 0] for mode in (os.X_OK, os.R_OK, os.W_OK)])
    if case.startswith("E2.") or case == "G2.owner-low":
        for name in ("bytes", "inodes"):
            low = case in ("E2." + name, "E2.both", "G2.owner-low")
            check(names.count("capacity_" + name + "_low") == int(low), "observe.floors")
        if case.startswith("E2.") and case != "E2.equal":
            check(report.retry.value == "automatic")
    if case == "G2.unavailable":
        check(trace.sample_errors == [errno.EACCES], "observe.capacity-errno")
        check(obs.capacity is None and "evidence_unavailable" in names and "archive_group_mismatch" in names, "observe.unavailable")
    readonly = case.endswith((".bind-ro", ".super-ro", ".readonly"))
    check(names.count("filesystem_read_only") == int(readonly), "observe.ro-count")
    if readonly:
        check(report.readiness.value == "blocked" and report.retry.value == "automatic", "observe.ro-retry")
    if case == "D1.mismatch":
        check(not trace.calls and obs.access is None)
    if case in ("C3.protected", "C3.unreadable", "D4.fallback", "D4.ancestor", "D4.unexplained"):
        check("administrative_denial" not in names and "temporary_restriction" not in names)
    if case == "D4.readonly":
        check([os.W_OK, -1, errno.EROFS] in trace.calls)
    if case in ("D1.profile", "D2.baseline", "D2.translated", "F3.namespace", "F3.profile"):
        c = obs.credentials
        check(c.thread_id == threading.get_native_id() and not any(c.capabilities)
              and c.no_new_privileges and c.uid.matches(os.getuid()) and c.gid.matches(os.getgid())
              and not c.supplementary_gids)
        for name, ns in (("mnt", c.mount_namespace), ("user", c.user_namespace)):
            s = os.stat("/proc/self/ns/" + name)
            check((s.st_dev, s.st_ino) == (ns.device, ns.inode))
        for key in ("uid", "gid"):
            check(sorted(astuple(r) for r in getattr(c, key + "_map").ranges) ==
                  sorted(structure(facts["maps"][key])))


READ_ONLY_CASES = {"E3.writable", "E3.bind-ro", "E3.super-ro",
                   "G3.writable", "G3.bind-ro", "G3.super-ro", "G3.wrong"}


def retain_e3(facts, obs, trace):
    """Export the application's single primary-window sample without resampling."""
    sample = obs.capacity
    check(sample is not None and obs.directory is not None and obs.identity is not None
          and sample.matches_finalized_walk(obs.directory)
          and sample.window is obs.identity.trace.window
          and sample.namespace == obs.identity.trace.namespace, "e3.window")
    storage = obs.identity.evidence
    meta = sample.metadata
    values = list(astuple(sample.evidence.measurement))
    check(type(sample.read_only) is bool and trace.samples == [values], "e3.sample")
    check(storage.uuid is not None and storage.uuid.device == meta.device
          and storage.effective_mount_id == meta.mount_id
          and obs.identity.trace.inode == meta.inode, "e3.identity")
    facts["e3"] = dict(window="W0", sample_index=0, counters=values,
                       read_only=sample.read_only, namespace=sample.namespace[1],
                       device="%d:%d" % meta.device, inode=meta.inode,
                       mount_id=meta.mount_id, uuid=storage.uuid.value)


def compare_stable(facts, obs, trace, topology):
    check(obs.state.value == "coherent" and obs.identity is not None, "stable.coherence")
    storage = obs.identity.evidence
    leaf = trace.walks[0][-1]
    facts["observed_topology"] = topology
    check(topology == facts["before"] and storage.effective_mount_id == leaf[-1]
          and storage.uuid is not None and storage.uuid.value == trace.uuid[0][-1]
          and storage.uuid.device == (os.major(leaf[3]), os.minor(leaf[3])), "stable.storage")
    entry = dict(walk=trace.walks[0], uuid=storage.uuid.value, topology=topology,
                 access=trace.calls, checks=facts["checks"], counters=trace.samples)
    history = facts.setdefault("stable_samples", [])
    history.append(entry)
    check(all(entry[k] == history[0][k] for k in entry if k != "counters"), "stable.repeat")


def structure(tokens):
    it = iter(map(int, tokens))
    return list(zip(it, it, it, strict=True))


def filter_call(number, code):
    """Deny exactly one syscall in this disposable, no-new-privileges child."""
    class Instruction(ctypes.Structure):
        _fields_ = [("code", ctypes.c_ushort), ("jt", ctypes.c_ubyte),
                    ("jf", ctypes.c_ubyte), ("k", ctypes.c_uint)]

    class Program(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ushort), ("instructions", ctypes.POINTER(Instruction))]

    instructions = (Instruction * 4)((32, 0, 0, 0), (21, 0, 1, number),
                                     (6, 0, 0, 0x50000 | code), (6, 0, 0, 0x7fff0000))
    require(ctypes.CDLL(None).prctl(22, 2, ctypes.byref(Program(4, instructions)), 0, 0) == 0)


def b2_evidence(case, policy, facts):
    """Pin the effective expectation before acquisition. Only B2 measures tmpfs."""
    facts["policy_uuid"] = policy.filesystem_uuid
    if case != "B2.wrong-type":
        return
    path = policy.mountpoint
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        mid = mount_id(fd)
        info = os.fstat(fd)
        rows = [line.split() for line in Path("/proc/self/mountinfo").read_text().splitlines()
                if line.partition(" ")[0] == str(mid)]
        require(len(rows) == 1, "b2.visible-row")
        row = rows[0]
        require(len(row) >= 10 and row[-4] == "-" and row[4] == str(path)
                and len(row[5]) + len(row[-1]) <= 1024, "b2.mount-fields")
        fs = os.fstatvfs(fd)
        facts["tmpfs"] = dict(namespace=os.stat("/proc/self/ns/mnt").st_ino,
                              mount_id=mid, parent_id=int(row[1]), device=row[2],
                              root=row[3], mountpoint=row[4], filesystem=row[-3],
                              options=row[5].split(","), super_options=row[-1].split(","),
                              inode=info.st_ino, st_dev=info.st_dev,
                              blocks=fs.f_blocks, fragment_bytes=fs.f_frsize)
        require(row[2] == f"{os.major(info.st_dev)}:{os.minor(info.st_dev)}",
                "b2.descriptor-device")
        sizes = [s for s in row[-1].split(",") if s.partition("=")[0] == "size"]
        require(len(sizes) == 1, "b2.size-option")
        match = re.fullmatch(r"size=([1-9][0-9]{0,9})([kKmM]?)", sizes[0])
        require(match is not None, "b2.size-format")
        unit = {"": 1, "k": 1024, "m": 1024**2}[match[2].lower()]
        facts["tmpfs"]["size_bytes"] = int(match[1]) * unit
    finally:
        os.close(fd)


def check_counts(case, facts, baseline, stage):
    observed = counts()
    if case == "F4.cycles":
        facts["cycle_counts"] = dict(baseline=baseline, observed=observed,
                                     iteration=facts["iteration"], stage=stage)
    check(observed == baseline, "observe.counts" if stage == "iteration" else "observe.final-profile")


def observe(p, path, barrier, end, reference, evidence=None):
    case = p["case"]
    facts = {} if evidence is None else evidence
    facts.update(maps=credentials(p), kernel=os.uname().release, libc=platform.libc_ver(),
                 python=platform.python_version(), widths=list(map(struct.calcsize, "lPi")),
                 endian=sys.byteorder, before=mount(path))
    require(facts["widths"] == [8, 8, 4] and sys.byteorder == "little", "observe.abi")
    require(facts["before"] == reference["mounts"], "observe.topology")
    require(facts["before"][0][0] == 1)
    if case != "B5.stack":
        require(all(b[2] == a[1] for a, b in zip(facts["before"], facts["before"][1:])), "observe.parents")
    if case == "B2.wrong-type":
        require(facts["before"][-1][5] == "tmpfs")
    if case == "B2.other-volume":
        require(facts["before"][-1][3] == p["b"]["device"])
    if case == "B2.sub-bind":
        require(facts["before"][-1][4] != "/")
    if case.endswith("bind-ro"):
        require(facts["before"][-1][-2:] == ("ro", "rw"))
    if case.endswith("super-ro"):
        require(facts["before"][-1][-1] == "ro")
    if case.endswith("writable") and case != "C3.writable":
        require(facts["before"][-1][-2:] == ("rw", "rw"))
    if case == "B5.stack":
        require(len(facts["before"]) == 3 and facts["before"][-2][0] == len(path.parts), "observe.stack-depth")
    if case == "B4.intervening":
        require(facts["before"][-1][0] == len(path.parent.parts))
    if case.startswith("C3.") or case in ("B3.absent", "G3.absent"):
        require(len(facts["before"]) == 1)
    facts["namespace"] = {n: os.stat("/proc/self/ns/" + n).st_ino for n in ("pid", "user", "mnt")}
    facts["tid"] = threading.get_native_id()
    if case == "A4.uuid":
        check(linux_mounts._GETFSUUID == 0x80111500)
        facts["ioctl"] = linux_mounts._GETFSUUID
    if case == "A1.platform":
        require((Path(sys.executable).parent.parent / "pyvenv.cfg").is_file())
    if case.startswith("A3."):
        require("Seccomp:\t2" in Path("/proc/self/status").read_text().splitlines(), "control.filter")
        facts["filter"] = "active"
    if case == "A5.filtered":
        filter_call(439, errno.ENOSYS)
    if case == "G2.unavailable":
        filter_call(44, errno.EACCES)  # AArch64 fstatfs
    expected = ServiceIdentity(p["uid"] + int(case == "D1.mismatch"), p["gid"], ())
    role = Role(p["role"])
    key = reference["source"]
    uuid = p["b" if case in ("B2.wrong-uuid", "G2.invalid", "G3.wrong") else "a"]["uuid"]
    if case in ("B1.root", "F2.object"):
        uuid = p["system"]["uuid"]
    floors = [1, 1]
    if case.startswith("E2.") or case == "G2.owner-low":
        size, _, _, available, _, _, inodes = reference["counters"]
        floors = [size * available + int(case != "E2.equal" and case != "E2.inodes"),
                  inodes + int(case != "E2.equal" and case != "E2.bytes")]
    policy = DeploymentPolicy(path, Path("/") if case in ("B1.root", "F2.object") else path,
                              "ext4", uuid, *floors)
    if case.startswith("B2.") or case in ("G2.invalid", "G3.wrong"):
        b2_evidence(case, policy, facts)
    if case in ("D1.profile", "D1.mismatch"):
        facts["expected_identity"] = dict(uid=expected.uid, gid=expected.gid,
                                          supplementary_gids=list(expected.supplementary_gids))
    baseline = counts()
    if case == "F4.cycles":
        facts["descriptors_threads"] = baseline
    old = resource.getrlimit(resource.RLIMIT_NOFILE)
    iterations = 1000 if case == "F4.cycles" else 2 if case == "F1.quiet" else 1
    peak = 0
    latency = []
    memory = []
    try:
        if case == "F4.pressure":
            limit = baseline[0] + 4
            require(old[0] == resource.RLIM_INFINITY or old[0] > limit, "pressure.soft-limit")
            facts["limits"] = [old[0], limit]
            resource.setrlimit(resource.RLIMIT_NOFILE, (limit, old[1]))
        for i in range(iterations):
            require(time.monotonic() < end, "observe.deadline")
            start = time.monotonic()
            from .transitions import Pause, WindowTrace
            if isinstance(barrier, Pause):
                trace = WindowTrace(path, barrier)
            elif case == "B5.churn":
                trace = ChurnTrace(path, barrier, p, facts)
            else:
                trace = Trace(path, barrier, case == "F4.pressure")
            facts.update(iteration=i+1, exhaustion=trace.exhaustion, walks=trace.walks,
                         conversions=trace.conversions, access=trace.calls)
            obs = linux_storage.acquire_storage_observation(policy, role, expected, operations=trace)
            if case in READ_ONLY_CASES:
                retain_e3(facts, obs, trace)
            result = assess_storage(policy, role, expected, obs)
            evaluate(case, result, trace, facts)
            target = reference.get("terminal", reference.get("leaf"))
            if target and trace.walks and trace.walks[0] and case != "F4.pressure":
                raw = trace.walks[0][-1]
                if case not in ("C1.owner", "C1.group", "C1.other", "G4.prefix",
                                "C3.inaccessible", "C2.inaccessible"):
                    check((raw[3], raw[4], *raw[:3]) == target, "observe.terminal-identity")
                    mid = reference.get("visible", facts["before"][-1][1])
                    check(raw[-1] == mid, "walk.visible-mount")
            if case == "C1.uid":
                check(target[3] != p["uid"] and stat.S_IMODE(target[2]) == 0o700)
            if case == "A5.filtered":
                check(any(error == errno.ENOSYS for _, _, error in trace.calls))
            if case in ("B2.other-volume", "B2.wrong-uuid", "G2.invalid", "G3.wrong"):
                check(trace.uuid == [[0, 17, 16, p[key]["uuid"]]] * 2, "observe.wrong-uuid")
            if reference["valid"]:
                check("storage_identity_valid" in [c.reason.value for c in result.report.checks], "observe.identity")
                check(trace.uuid == [[0, 17, 16, p[key]["uuid"]]] * 2, "observe.ioctl")
                if case != "G2.unavailable":
                    check(obs.capacity is not None and len(trace.samples) == 1, "observe.capacity")
                    check(list(astuple(obs.capacity.evidence.measurement)) == trace.samples[0], "observe.counters")
                    check(obs.capacity.read_only == ("ro" in facts["before"][-1][-2:]), "observe.readonly")
            if case.startswith(("E1.", "E2.", "G2.owner")):
                check(("capacity_valid" in [x.reason.value for x in result.report.checks])
                      == (case in ("E1.accounting", "E2.equal")))
                facts["reserved_blocks"] = reference["counters"][2] - reference["counters"][3]
                check(trace.samples == [reference["counters"]], "observe.reference")
            if reference["valid"] and case not in ("A5.filtered", "D1.mismatch", "G2.unavailable"):
                check(obs.access is not None and obs.access.consistent, "observe.access")
            if case.startswith(("F1.", "G1.", "B1.", "F4.cycles")) or case == "C1.valid":
                check(obs.state.value == "coherent", "observe.coherence")
            if case in ("F1.quiet", "B5.churn"):
                compare_stable(facts, obs, trace, mount(path))
            if case == "F4.deep":
                check(len(trace.walks[0]) == 32 and 66 <= trace.peak <= 67, "observe.peak")
            latency.append(time.monotonic() - start)
            peak = max(peak, trace.peak)
            if i % 100 == 0 or i == iterations - 1:
                memory.append(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
            if case != "F4.pressure":
                check_counts(case, facts, baseline, "iteration")
    finally:
        resource.setrlimit(resource.RLIMIT_NOFILE, old)
    check_counts(case, facts, baseline, "final")
    check(credentials(p) == facts["maps"], "observe.final-profile")
    facts.update(after=mount(path), cycles=iterations, maximum_seconds=max(latency),
                 peak=peak, rss=memory, descriptors_threads=baseline, floors=floors)
    if case in ("F2.mount", "F2.restriction", "G3.disputed", "G4.prefix"):
        check(facts["before"] != facts["after"], "observe.transition")
    if case == "F2.object":
        check(len(trace.walks) == 2 and all(trace.walks)
              and trace.walks[0][-1][4] != trace.walks[1][-1][4], "object.second-walk")
    if not barrier:
        check(facts["after"] == facts["before"], "observe.final-topology")
    return facts
