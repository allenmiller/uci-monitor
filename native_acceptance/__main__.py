"""Inventory by default. Only accept a root-issued one-run ticket in tmpfs."""
import argparse
import json
import os
from pathlib import Path
import signal
import stat
import sys

from .contract import OUT, ROOT, inspect_guest, load, require, reserve, run
from .matrix import CASES, select


class ObserverOnly:
    """Use a separately prepared stable control, without administrator operations."""
    def prepare(self, p, end, record):
        from .fixtures import A, secure
        from .observe import mount, counters, credentials
        credentials(p)
        inspect_guest(p)
        secure(ROOT)
        require(A.resolve(strict=True) == A)
        rows = mount(A)
        require(len(rows) == 2 and rows[-1][0] == len(A.parts)
                and rows[-1][3:] == (p["a"]["device"], "/", "ext4", "rw", "rw"))
        s = A.stat()
        mode = 0o500 if p["case"] == "A3.deny" else 0o700
        require((s.st_uid, s.st_gid, stat.S_IMODE(s.st_mode), s.st_ino)
                == (p["uid"], p["gid"], mode, 2), "control.fixture")
        self.ref = dict(leaf=(s.st_dev, s.st_ino, s.st_mode, s.st_uid, s.st_gid),
                        source="a", valid=True, mounts=rows, counters=counters(os.statvfs(A)))
        record.update(reference=self.ref, setup="U", expected=p["case"])

    def observe(self, p, end, record):
        from .fixtures import A
        from .observe import observe
        observe(p, A, None, end, self.ref, record.setdefault("observations", {}))

    def cleanup(self, p, end, record):
        control = p if p["case"] == "A3.deny" else dict(p, case="C1.valid")
        self.observe(control, end, record.setdefault("control", {}))
        inspect_guest(p)
        record["stable"] = "coherent"


def execute(pin, approval):
    require(sys.platform == "linux" and sys.flags.isolated and sys.dont_write_bytecode)
    require(sys.flags.no_site and not sys.flags.optimize)
    require(OUT.resolve(strict=True) == OUT and OUT.stat().st_uid == 0)
    require(stat.S_IMODE(OUT.stat().st_mode) == 0o755)
    require(any(line.split()[4] == "/run" and line.split()[-3] == "tmpfs"
                for line in Path("/proc/self/mountinfo").read_text().splitlines()))
    ticket = OUT / "request.json"
    s = ticket.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_uid == 0 and not s.st_mode & 0o022 and s.st_size <= 8192)
    p = load(ticket.read_bytes(), pin)
    require(p["approval"] == approval)
    privileged = select(p["case"], p["environment"], p["role"]) == "P"
    require(os.getuid() == os.geteuid() == (0 if privileged else p["uid"]))
    directory = OUT / ("admin" if privileged else "observer")
    require(directory.stat().st_dev == OUT.stat().st_dev)
    require(not any(line.split()[4].startswith(str(OUT))
                    for line in Path("/proc/self/mountinfo").read_text().splitlines()))
    target = reserve(directory, p)
    os.umask(0o077)
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.alarm(p["deadline"])
    try:
        from .fixtures import Fixture
        actor = Fixture() if privileged else ObserverOnly()
        summary = run(p, pin, target, actor)
        print(json.dumps(summary))
        return int(summary["status"] != "PASS")
    finally:
        signal.alarm(0)


def main(argv=None):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("action", nargs="?", choices=("list", "execute"), default="list")
    parser.add_argument("pin", nargs="?")
    parser.add_argument("approval", nargs="?")
    args = parser.parse_args(argv)
    if args.action == "list":
        if args.pin or args.approval:
            parser.error("unexpected input")
        for case, (env, privilege) in CASES.items():
            print(case, env, privilege, "NOT_RUN")
        return 0
    if not args.pin or not args.approval:
        parser.error("require ticket digest and exact approval")
    try:
        return execute(args.pin, args.approval)
    except BaseException:
        print("STOP. Verify private records and actual state. Never replay.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
