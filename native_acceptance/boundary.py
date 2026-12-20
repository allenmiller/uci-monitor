"""One fresh, parent-authenticated rendezvous per native superblock command."""
import json
import os
from pathlib import Path
import re
import secrets
from select import select
import socket
import stat
import struct
import subprocess
import time

from .contract import OUT, ROOT, digest, require, unique

CASES = ("E3.super-ro", "G3.super-ro")
DOMAIN = "uci-ro3-native-v1"
LIMIT = 8192
AGE = 100_000_000
GAP = 5_000_000


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def decode(raw):
    require(0 < len(raw) <= LIMIT, "boundary.size")
    value = json.loads(raw, object_pairs_hook=unique)
    require(type(value) is dict and encode(value) == raw, "boundary.encoding")
    return value


def remaining(end):
    left = end - time.monotonic_ns()
    require(left > 0, "boundary.deadline")
    return min(5, left / 1e9)


def send(sock, value, end):
    raw = encode(value)
    require(len(raw) <= LIMIT, "boundary.size")
    sock.settimeout(remaining(end))
    require(sock.send(raw) == len(raw), "boundary.short-send")


def receive(sock, end):
    sock.settimeout(remaining(end))
    raw, ancillary, flags, _ = sock.recvmsg(LIMIT, 0)
    require(not ancillary and not flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC),
            "boundary.truncated")
    return decode(raw)


def process(pid):
    base = Path("/proc") / str(pid)
    fields = (base / "stat").read_text().rsplit(")", 1)[1].split()
    require(fields[0] not in ("Z", "X", "x"), "boundary.dead-peer")
    return [pid, int(fields[19]), (base / "ns/mnt").stat().st_ino]


def peer(sock, expected):
    raw = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
    require(struct.unpack("=iII", raw) == (expected[0], 0, 0)
            and process(expected[0]) == expected, "boundary.peer")


def endpoint(run):
    require(re.fullmatch("[a-z][a-z0-9-]{2,31}", run))
    return Path("/run") / ("uci-ro3-" + run) / "gate"


def endpoint_id(path):
    parent = path.parent
    require(parent.parent == Path("/run") and parent.resolve(strict=True) == parent,
            "boundary.location")
    base = Path("/run").lstat()
    require(stat.S_ISDIR(base.st_mode) and base.st_uid == 0 and not base.st_mode & 0o022)
    ids = []
    for item, mode in ((parent, stat.S_IFDIR | 0o700), (path, stat.S_IFSOCK | 0o600)):
        s = item.lstat()
        require(s.st_dev == base.st_dev and s.st_uid == s.st_gid == 0 and s.st_mode == mode,
                "boundary.permissions")
        ids.append(s.st_ino)
    return ids


def binding(p, pin, parent, child, layer, deadline):
    require(p["case"] in CASES and parent[2] == child[2] == p["namespace"])
    return dict(domain=DOMAIN, request=pin, run=p["run"], case=p["case"], role=p["role"],
                boot=p["boot"], supervisor=parent, fixture=child, layer=layer, deadline=deadline,
                source=[p[k] for k in ("runner", "runner_sha", "application", "application_sha")],
                disks=[p["a"], p["b"]], namespace=p["namespace"])


def validate_grant(grant, request, started, end):
    require(request["domain"] == DOMAIN, "boundary.domain")
    return validate_response(grant, request, started, end, "grant")


def validate_response(grant, request, started, end, kind):
    fields = {"first", "last", "expires", "evidence"}
    require(set(grant) == fields | {"kind", "request"} and grant["kind"] == kind
            and grant["request"] == digest(encode(request))
            and re.fullmatch("[0-9a-f]{64}", grant["evidence"]), "boundary.grant")
    first, last, expires = (grant[k] for k in ("first", "last", "expires"))
    require(all(type(x) is int for x in (first, last, expires))
            and started <= first < last <= time.monotonic_ns()
            and last < expires <= min(first + AGE, last + GAP, end), "boundary.interval")
    return expires


def authenticate(sock, parent, child, path, ids):
    require(os.getppid() == parent[0] and process(os.getpid()) == child
            and endpoint_id(path) == ids, "boundary.identity")
    peer(sock, parent)


def prepare(sock, request, grant, record):
    """Same work after grant validation for the native and inert clients."""
    authenticate(sock, request["supervisor"], request["fixture"],
                 endpoint(request["run"]), request["endpoint"])
    require(not select([sock], [], [], 0)[0], "boundary.unexpected")
    receipt = dict(kind="result", grant=digest(encode(grant)), status="uncertain")
    record.setdefault("boundaries", []).append(receipt)
    flag, end = request["direction"], request["deadline"]
    require(flag in ("ro", "rw"))
    args = ["/usr/bin/mount", "-n", "-o", "remount," + flag + ",nodev,nosuid,noexec", ROOT / "a"]
    options = dict(check=True, timeout=remaining(end), stdin=subprocess.DEVNULL,
                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                   env={"LC_ALL": "C", "PATH": "/usr/bin:/usr/sbin"})
    return receipt, args, options


def mark_attempt(receipt, expires, end):
    """A userspace dispatch attempt says nothing about kernel entry."""
    stamp = time.monotonic_ns()
    require(stamp < min(expires, end), "boundary.expired")
    receipt["dispatch"] = stamp


def finish(sock, receipt, end):
    receipt["finished"] = time.monotonic_ns()
    send(sock, receipt, end)


def dispatch(sock, request, grant, started, record):
    end = request["deadline"]
    expires = validate_grant(grant, request, started, end)
    receipt, args, options = prepare(sock, request, grant, record)
    try:
        mark_attempt(receipt, expires, end)
        subprocess.run(args, **options)
        receipt["status"] = "returned"
    except BaseException as primary:
        try:
            receipt["error"] = type(primary).__name__
            if isinstance(primary, subprocess.CalledProcessError):
                receipt["returncode"] = primary.returncode
            finish(sock, receipt, end)
        except BaseException as secondary:
            receipt["secondary"] = type(secondary).__name__
            primary.add_note("boundary receipt: " + type(secondary).__name__)
        raise
    finish(sock, receipt, end)
    return receipt


class Boundary:
    def __init__(self, p, record, end):
        pin = record["request"]
        require(digest((OUT / "request.json").read_bytes()) == pin)
        self.path = endpoint(p["run"])
        self.ids = endpoint_id(self.path)
        self.end = int(end * 1e9)
        self.parent = process(os.getppid())
        self.child = process(os.getpid())
        self.context = binding(p, pin, self.parent, self.child, record["layers"], self.end)
        self.record = record
        self.next = "ro"

    def transition(self, flag):
        expected, self.next = self.next, None
        require(flag in ("ro", "rw") and flag == expected, "boundary.order")
        require(not Path("/proc/thread-self/children").read_text().strip(), "boundary.children")
        result = None
        if flag == "rw":
            require(self.record["child_exit"] == 0 and self.record["execution"] == "PASS"
                    and self.record["phase"] == "cleanup", "boundary.observer")
            result = digest(encode(self.record["observations"]))
        request = dict(self.context, kind="request", direction=flag, ordinal=1 if flag == "ro" else 2,
                       nonce=secrets.token_hex(32), observed=result, endpoint=self.ids)
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as sock:
            sock.settimeout(remaining(self.end))
            sock.connect(str(self.path))
            authenticate(sock, self.parent, self.child, self.path, self.ids)
            started = time.monotonic_ns()
            send(sock, request, self.end)
            grant = receive(sock, self.end)
            receipt = dispatch(sock, request, grant, started, self.record)
            require(receive(sock, self.end) == dict(kind="verified", result=digest(encode(receipt))),
                    "boundary.post")
        if flag == "ro":
            self.next = "rw"
