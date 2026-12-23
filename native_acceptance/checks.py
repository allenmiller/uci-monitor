"""Synthetic only. No execution adapter, admin operation or actual Linux provider calls."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
from dataclasses import replace
import errno
import unittest
from unittest.mock import Mock, patch
from uuid import UUID

from . import contract as c, matrix, fixtures, observe
from .__main__ import main


def ticket(case="C1.valid"):
    p = dict(case=case, environment="V", role="collector", run="sample", deadline=15,
             uid=1001, gid=1002, boot=str(UUID(int=99)), namespace=6, initial_namespace=4,
             user_namespace=1, application="a"*40, runner="b"*40,
             approval=f"P/sample/{case}/collector")
    for name in ("provenance", "regression", "headers", "application_sha", "runner_sha",
                 "uid_map", "gid_map"):
        p[name] = c.digest(name.encode())
    for i, key in enumerate(("system", "a", "b"), 1):
        p[key] = dict(node="vd" + chr(96+i), serial="test" + str(i),
                      uuid=str(UUID(int=i)), device="9:" + str(i))
    return p


def load(p):
    raw = json.dumps(p).encode()
    return c.load(raw, c.digest(raw))


class Inventory(unittest.TestCase):
    def test_inventory(self):
        families = {key.split(".")[0].replace("F5S", "F5") for key in matrix.CASES}
        self.assertEqual(families, {letter + str(i+1) for letter, n in zip("ABCDEFGH", [5,5,4,4,3,6,5,6])
                                    for i in range(n)})
        self.assertEqual(len(matrix.CASES), 123)
        self.assertEqual(len(matrix.CASES), sum(len(line.split())-3 for line in
                         matrix.ROWS.strip().splitlines()) +
                         sum(len(v.split()) for v in matrix.SYNTHETIC.values()))

    def test_default(self):
        with patch("native_acceptance.__main__.execute") as execute, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main([]), 0)
            execute.assert_not_called()
            self.assertEqual(out.getvalue().count("NOT_RUN"), len(matrix.CASES))

    def test_environment(self):
        for name, (scope, privilege) in matrix.CASES.items():
            for env in ("V", "T", "S", "Y", "VT", ""):
                for role in ("collector", "compressor"):
                    if env == "V" and "V" in scope and name not in ("F5.withdrawal", "D4.unexplained"):
                        self.assertEqual(matrix.select(name, env, role), privilege)
                    else:
                        with self.assertRaises(ValueError):
                            matrix.select(name, env, role)

    def test_barriers(self):
        self.assertTrue(all(matrix.CASES[x] == ("VTS", "P") or x == "B5.churn"
                            for x in fixtures.CHANGES))

    def test_privilege(self):
        with self.assertRaises(c.Blocked):
            load(ticket("A1.platform"))

    def test_missing_argument(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["execute"])


class Requests(unittest.TestCase):
    def test_exact(self):
        self.assertEqual(load(ticket()), ticket())

    def test_pin(self):
        with self.assertRaises(c.Blocked):
            c.load(b"{}", "0"*64)

    def test_duplicate(self):
        raw = b'{"case":1,"case":1}'
        with self.assertRaises(c.Blocked):
            c.load(raw, c.digest(raw))

    def test_missing(self):
        for name in ticket():
            p = ticket()
            del p[name]
            with self.assertRaises(c.Blocked):
                load(p)

    def test_extra_target(self):
        with self.assertRaises(c.Blocked):
            load(dict(ticket(), path="/unexpected"))

    def test_wrong_inputs(self):
        for field, bad in (("namespace", 4), ("uid", 0), ("gid", True), ("run", "../outside"),
                           ("approval", "P"), ("runner_sha", "invalid"), ("application", "main"),
                           ("role", "root"), ("case", "*"), ("environment", "T"),
                           ("deadline", 0), ("deadline", 91), ("deadline", True)):
            with self.subTest(field=field), self.assertRaises((ValueError, KeyError, c.Blocked)):
                load(dict(ticket(), **{field: bad}))

    def test_conflict(self):
        for field in ticket()["system"]:
            p = ticket()
            p["a"][field] = p["system"][field]
            with self.assertRaises(c.Blocked):
                load(p)

    def test_device(self):
        for value in ("/dev/vdb", "../disk", "sda", "vd*", "vda1"):
            p = ticket()
            p["a"]["node"] = value
            with self.assertRaises(c.Blocked):
                load(p)

    def test_no_system_bind(self):
        f = fixtures.Fixture()
        f.run_id = "sample"
        with patch.object(fixtures, "tool") as tool, self.assertRaises(c.Blocked):
            f.bind(Path("/"), fixtures.A)
        tool.assert_not_called()

    def test_no_transition_replay(self):
        f = fixtures.Fixture()
        f.bound, f.case = True, "F2.mount"
        with self.assertRaises(c.Blocked):
            f.transition()

    def test_source_change(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "fake.py"
            path.write_text("first")
            before = c.source_hash(path.parent)
            path.write_text("second")
            self.assertNotEqual(before, c.source_hash(path.parent))


class Results(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name).resolve()
        self.p = load(ticket())
        self.target = c.reserve(self.directory, self.p)
        self.actor = Mock()

    def result(self):
        return c.run(self.p, "a"*64, self.target, self.actor)

    def test_verified(self):
        r = self.result()
        self.assertEqual((r["execution"], r["cleanup"], r["status"]), ("PASS",)*3)
        private = self.target / "private.json"
        summary = json.loads((self.target / "summary.json").read_text())
        self.assertEqual(summary["sha256"], c.digest(private.read_bytes()))
        self.assertEqual(private.stat().st_mode & 0o777, 0o600)

    def test_no_overwrite(self):
        self.result()
        with self.assertRaises(FileExistsError):
            self.result()
        self.actor.prepare.assert_called_once()

    def test_collision(self):
        with self.assertRaises(FileExistsError):
            c.reserve(self.directory, self.p)

    def test_reject_public(self):
        self.directory.chmod(0o755)
        with self.assertRaises(c.Blocked):
            c.reserve(self.directory, self.p)

    def test_preflight(self):
        self.actor.prepare.side_effect = c.Blocked
        r = self.result()
        self.assertEqual((r["execution"], r["status"]), ("NOT_RUN", "BLOCKED"))
        self.actor.observe.assert_not_called()

    def test_contradiction(self):
        self.actor.observe.side_effect = c.Failed
        self.assertEqual(self.result()["status"], "FAIL")
        self.actor.cleanup.assert_not_called()

    def test_interrupted(self):
        self.actor.observe.side_effect = KeyboardInterrupt
        r = self.result()
        self.assertEqual((r["execution"], r["status"]), ("uncertain", "BLOCKED"))

    def test_deadline(self):
        with patch.object(c.time, "monotonic", side_effect=[0, 15, 16]):
            self.assertEqual(self.result()["status"], "BLOCKED")
        self.actor.observe.assert_not_called()

    def test_cleanup_failure(self):
        self.actor.cleanup.side_effect = OSError
        r = self.result()
        self.assertEqual((r["execution"], r["cleanup"], r["status"]), ("PASS", "FAIL", "FAIL"))

    def test_cleanup_uncertain(self):
        self.actor.cleanup.side_effect = KeyboardInterrupt
        r = self.result()
        self.assertEqual((r["execution"], r["cleanup"], r["status"]), ("PASS", "uncertain", "BLOCKED"))

    def test_private_checkpoint(self):
        def mismatch(p, end, record):
            record["observations"]["iteration"] = 2
            c.check(False, "stable.repeat")
        self.actor.observe.side_effect = mismatch
        summary = self.result()
        private = json.loads((self.target / "private.json").read_text())
        self.assertEqual(private["checkpoint"], "stable.repeat")
        self.assertEqual(private["observations"]["iteration"], 2)
        self.assertNotIn("checkpoint", summary)
        self.assertEqual(summary["status"], "FAIL")

    def test_cleanup_checkpoint(self):
        self.actor.cleanup.side_effect = lambda *args: c.check(False, "object.parked")
        self.result()
        private = json.loads((self.target / "private.json").read_text())
        self.assertEqual(private["checkpoint"], "object.parked")
        self.assertEqual(private["cleanup"], "FAIL")

    def test_exception_redaction(self):
        self.actor.observe.side_effect = RuntimeError("private-test-value")
        self.assertEqual(self.result()["status"], "BLOCKED")
        for path in self.target.iterdir():
            self.assertNotIn("private-test-value", path.read_text())

    def test_summary_redaction(self):
        self.actor.observe.side_effect = lambda p, end, record: record.update(observations=p)
        self.result()
        summary = (self.target / "summary.json").read_text()
        for value in (self.p["a"]["uuid"], self.p["a"]["serial"], "namespace", "provenance"):
            self.assertNotIn(value, summary)


class Integration(unittest.TestCase):
    def sample(self, change=lambda script: None, **policy):
        from tests.test_linux_storage import Script, POLICY, EXPECTED, Role
        script = Script()
        role = Role.COLLECTOR
        change(script)
        request = replace(POLICY, **policy)
        obs = observe.linux_storage.acquire_storage_observation(request, role, EXPECTED, operations=script)
        result = observe.assess_storage(request, role, EXPECTED, obs)
        trace = observe.Trace(POLICY.archive_directory, None)
        trace.walks = [[[*script.metadata[i][:3], os.makedev(*script.metadata[i][3]),
                         script.metadata[i][4], script.mounts[i]] for i in range(3)]] * 2
        trace.calls = [[mode, *script.answers.get((fd, mode), (0, 0))] for fd, mode in script.calls]
        trace.access_indices = [fd for fd, _ in script.calls]
        return result, trace

    def test_default_authority(self):
        result, trace = self.sample()
        facts = {}
        observe.evaluate("G1.untrusted", result, trace, facts)
        self.assertFalse(result.evidence.directory.context_verified)
        self.assertIn("access_unavailable", str(facts["checks"]))

    def test_capacity_floors(self):
        for variant in ("equal", "bytes", "inodes", "both"):
            result, trace = self.sample(
                minimum_available_bytes=4096*80 + int(variant in ("bytes", "both")),
                minimum_available_inodes=30 + int(variant in ("inodes", "both")))
            observe.evaluate("E2." + variant, result, trace, {})

    def test_wrong_uuid(self):
        result, trace = self.sample(filesystem_uuid=str(UUID(int=4)))
        observe.evaluate("B2.wrong-uuid", result, trace, {})

    def test_readonly(self):
        def remount(script):
            script.flags = 1
            script.tables = [t.replace("fake rw", "fake ro") for t in script.tables]
        result, trace = self.sample(remount)
        observe.evaluate("G3.super-ro", result, trace, {})
        with self.assertRaises(c.Failed):
            observe.evaluate("G3.writable", result, trace, {})

    def test_filtered(self):
        result, trace = self.sample(lambda s: s.answers.update({(0, os.X_OK): (-1, errno.ENOSYS)}))
        observe.evaluate("A5.filtered", result, trace, {})

    def test_access(self):
        result, trace = self.sample()
        observe.evaluate("D3.allowed", result, trace, {})
        trace.calls.pop()
        with self.assertRaises(c.Failed):
            observe.evaluate("D3.allowed", result, trace, {})

    def test_absent(self):
        from tests.test_linux_directory import ROOT
        def fallback(script):
            script.tables = [ROOT] * 4
            for fd in (2, 3, 12, 13):
                script.metadata[fd] = (0o40755, 0, 0, (8, 1), 4)
                script.mounts[fd] = 10
            script.answers[2, os.W_OK] = (-1, errno.EACCES)
        result, trace = self.sample(fallback)
        observe.evaluate("C3.protected", result, trace, {})

    def test_combined(self):
        def wrong_owner(script):
            for fd in (2, 3, 12, 13):
                script.metadata[fd] = (0o40750, 0, *script.metadata[fd][2:])
        result, trace = self.sample(wrong_owner, minimum_available_bytes=4096*81,
                                    minimum_available_inodes=31)
        observe.evaluate("G2.owner-low", result, trace, {})

    def test_wrong_oracle(self):
        result, trace = self.sample()
        with self.assertRaises(c.Failed):
            observe.evaluate("F2.object", result, trace, {})

    def test_over_budget(self):
        result, trace = self.sample()
        trace.peak = 68
        with self.assertRaises(c.Failed):
            observe.evaluate("G1.untrusted", result, trace, {})

    def test_duplicate_capacity(self):
        result, trace = self.sample()
        trace.samples = [[], []]
        with self.assertRaises(c.Failed):
            observe.evaluate("E1.accounting", result, trace, {})

    def test_leak(self):
        result, trace = self.sample()
        trace.live.add(3)
        with self.assertRaises(c.Failed):
            observe.evaluate("G1.untrusted", result, trace, {})


class Proofs(unittest.TestCase):
    def setUp(self):
        self.p = ticket()
        flags = "disposable private_backing isolated no_passthrough protected_system exclusive " \
                "markers_verified recovery_ready watchdog proc_verified mapping_verified no_quota"
        self.proofs = dict(provenance=dict(self.p, inventory="a"*64,
                                          **dict.fromkeys(flags.split(), True)),
                           regression=dict(application=self.p["application"], status="PASS", record="b"*64),
                           headers=dict(abi="aarch64", faccessat2=439, flags=0x1200,
                                        getfsuuid=0x80111500, fstatfs=44, record="c"*64))

    def test_match(self):
        c.compare_proofs(self.p, self.proofs)

    def test_ambiguous_backing(self):
        for flag in ("private_backing", "protected_system", "exclusive", "watchdog", "recovery_ready"):
            with patch.dict(self.proofs["provenance"], {flag: 1}), self.assertRaises(c.Blocked):
                c.compare_proofs(self.p, self.proofs)

    def test_stale_identity(self):
        self.proofs["provenance"]["system"] = self.p["b"]
        with self.assertRaises(c.Blocked):
            c.compare_proofs(self.p, self.proofs)

    def test_unverified_revision(self):
        self.proofs["regression"]["application"] = "d"*40
        with self.assertRaises(c.Blocked):
            c.compare_proofs(self.p, self.proofs)

    def test_wrong_header(self):
        self.proofs["headers"]["flags"] = 0
        with self.assertRaises(c.Blocked):
            c.compare_proofs(self.p, self.proofs)

    def test_no_stale_reuse(self):
        self.p["case"] = "F3.namespace"
        self.proofs["provenance"].update(prior_record="a"*64, prior_namespace=self.p["namespace"])
        with self.assertRaises(c.Blocked):
            c.compare_proofs(self.p, self.proofs)

    def test_budget(self):
        opts = dict(elapsed=0, payload=0, metadata=0, device_bytes=0, pending=0,
                    extra_payload=8*2**30, extra_metadata=8, overhead=2**30, healthy=True)
        self.assertTrue(matrix.h4_budget(**opts))
        for field, bad in (("elapsed", 14400), ("extra_payload", 16*2**30+1),
                           ("extra_metadata", 2001), ("pending", 1), ("device_bytes", None),
                           ("device_bytes", 11*2**30), ("overhead", 0), ("healthy", False)):
            with self.subTest(field=field):
                self.assertFalse(matrix.h4_budget(**dict(opts, **{field: bad})))

    def test_unknown_transition(self):
        fixture = fixtures.Fixture()
        fixture.case = "F5.withdrawal"
        with self.assertRaises(c.Blocked):
            fixture.transition()

    def test_descriptor_replacement(self):
        f = fixtures.Fixture()
        f.case = "F2.mount"
        f.before = {fixtures.A: (1, 2)}
        with patch.object(fixtures, "identity", return_value=(2, 3)), \
                patch.object(fixtures, "tool") as tool, self.assertRaises(c.Blocked):
            f.transition()
        tool.assert_not_called()


class FixtureReview(unittest.TestCase):
    def object_trial(self, before_change=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        for name in ("a", "b"):
            (root / name).mkdir()
        owners = {}
        real_identity = fixtures.identity

        def identity(path):
            dev, ino, mode, *_ = real_identity(path)
            return dev, ino, mode, *owners.get(ino, (0, 0))

        def change_mode(path, uid, gid, mode):
            owners[path.stat().st_ino] = uid, gid
            path.chmod(mode)

        fixture = fixtures.Fixture()
        record = {}
        mocks = contextlib.ExitStack()
        self.addCleanup(mocks.close)
        mocks.enter_context(patch.multiple(fixtures, ROOT=root, A=root/"a", B=root/"b",
                                          identity=identity, validate=Mock(), mount=Mock(return_value=[("root",)])))
        mocks.enter_context(patch.multiple(os, getuid=lambda: 0, geteuid=lambda: 0))
        mocks.enter_context(patch.object(Path, "read_bytes", return_value=b"layout"))
        mocks.enter_context(patch.object(Path, "read_text", return_value=""))
        mocks.enter_context(patch.object(os, "listdir", return_value=[]))
        mocks.enter_context(patch.object(fixtures.Fixture, "facts", return_value={}))
        fixture.mode = change_mode
        t = fixtures.transitions

        def pin(f, p, record):
            f.mount_pins = f.fallback_pins = {str(k):11 for k in (f.parent, f.path, f.other)}

        def obj(fd):
            st = os.fstat(fd)
            uid, gid = owners.get(st.st_ino, (0, 0))
            dev = f"{os.major(st.st_dev)}:{os.minor(st.st_dev)}"
            return [dev, st.st_ino, st.st_mode, uid, gid, [11, 9, 0]]

        def anchor(stack, path):
            fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            stack.callback(os.close, fd)
            return fd

        def move(src, name, dst, target):
            os.rename(name, target, src_dir_fd=src, dst_dir_fd=dst)

        def own(fd, uid, gid):
            owners[os.fstat(fd).st_ino] = (uid, gid)

        mocks.enter_context(patch.multiple(t.kernel, obj=obj, anchor=anchor))
        mocks.enter_context(patch.object(os, "fchown", side_effect=own))
        mocks.enter_context(patch.multiple(t, establish=pin, move_exclusive=move, table=lambda:{}))
        with patch.object(t, "platform_gate"):
            fixture.prepare(ticket("F2.object"), float("inf"), record)
        if before_change:
            before_change(fixture)
        fixture.transition(recheck=Mock())
        self.addCleanup(fixture.replacement.close)
        return fixture, record["objects"]

    def test_object_sequence(self):
        f, ids = self.object_trial()
        self.assertNotEqual(ids["original"], ids["prepared"])
        self.assertEqual(ids["original"][:2], ids["prepared"][:2])
        self.assertNotEqual(ids["prepared"][:2], ids["replacement"][:2])
        f.restore()
        self.assertEqual(ids["restored"], ids["original"])
        self.assertFalse(f.base.exists())

    def test_replacement_swapped_before_chown(self):
        def substitute(f):
            original = f.remember

            def remember(path):
                original(path)
                path.rename(f.other/"held")
                path.mkdir(mode=0o700)
            f.remember = remember
            self.attempt = f

        with self.assertRaises(c.Failed) as failure:
            self.object_trial(substitute)
        self.assertEqual(failure.exception.checkpoint, "object.created")
        os.fchown.assert_not_called()
        self.assertIsNone(self.attempt.replacement)
        self.assertTrue(self.attempt.path.is_dir())
        self.assertTrue((self.attempt.other/"initial").is_dir())

    def test_swapped_replacement_retained_on_cleanup(self):
        f, _ = self.object_trial()
        f.path.rename(f.other/"different")
        f.path.mkdir(mode=0o700)
        new = f.path.stat().st_ino
        with self.assertRaises(c.Failed):
            f.restore()
        self.assertEqual(f.path.stat().st_ino, new)
        self.assertTrue((f.other/"initial").exists())
        self.assertEqual(os.fchown.call_count, 1)
        with self.assertRaises(OSError):
            os.fstat(f.replacement.new)

    def test_parked_change_retained(self):
        f, ids = self.object_trial()
        (f.other / "initial").chmod(0o750)
        with self.assertRaises(c.Failed) as exc:
            f.restore()
        self.assertEqual(exc.exception.checkpoint, "object.parked")
        self.assertTrue(f.path.exists())
        self.assertNotIn("restored", ids)

    def test_replacement_change_retained(self):
        f, _ = self.object_trial()
        f.path.chmod(0o755)
        with self.assertRaises(c.Failed) as exc:
            f.restore()
        self.assertEqual(exc.exception.checkpoint, "object.remove")
        self.assertTrue(f.path.exists())

    def stack(self):
        f = fixtures.Fixture()
        f.end = 100
        f.layout = b"original"
        path = Path("/example")
        root = ((1, 7, 1, "8:1", "/", "ext4"), 1, 10)
        lower = ((2, 89, 7, "8:2", "/", "ext4"), 2, 2)
        upper = ((2, 23, 89, "8:3", "/", "ext4"), 3, 2)
        with patch.object(fixtures, "visible", side_effect=[lower, upper]):
            f.own_mount(path, root)
            f.own_mount(path, lower)
        return f, path, root, lower, upper

    def test_visible_fd_beats_sort(self):
        _, path, root, lower, upper = self.stack()
        from types import SimpleNamespace
        with patch.object(os, "O_PATH", 0, create=True), patch.object(os, "open", return_value=8), \
                patch.object(os, "close"), patch.object(os, "fstat", return_value=SimpleNamespace(
                    st_dev=os.makedev(8, 3), st_ino=2)), patch.object(fixtures, "mount_id", return_value=23), \
                patch.object(fixtures, "mount", return_value=[root[0], upper[0], lower[0]]):
            self.assertEqual(fixtures.visible(path)[0], upper[0])

    def test_decreasing_ids_unwind(self):
        f, path, root, lower, upper = self.stack()
        with patch.object(Path, "resolve", return_value=path), patch.object(Path, "read_bytes", return_value=f.layout), \
                patch.object(fixtures, "visible", side_effect=[upper, lower, lower, root]), \
                patch.object(fixtures, "tool") as tool:
            f.unmount_owned()
            self.assertEqual(tool.call_count, 2)
            self.assertFalse(f.stack)

    def test_foreign_top_refused(self):
        f, path, _, _, upper = self.stack()
        with patch.object(Path, "resolve", return_value=path), patch.object(fixtures, "visible",
                return_value=(upper[0], 5, 2)), patch.object(fixtures, "tool") as tool:
            with self.assertRaises(c.Failed):
                f.unmount_owned()
            tool.assert_not_called()

    def test_wrong_lower_stops_teardown(self):
        f, path, root, _, upper = self.stack()
        with patch.object(Path, "resolve", return_value=path), patch.object(fixtures, "visible",
                side_effect=[upper, root]), patch.object(fixtures, "tool") as tool:
            with self.assertRaises(c.Failed):
                f.unmount_owned()
            tool.assert_called_once()


class ComparisonReview(unittest.TestCase):
    sample = Integration.sample

    def test_access_profiles(self):
        for case, mode in (("A3.permit", 0o700), ("A3.deny", 0o500), ("D3.denied", 0o100)):
            def profile(script):
                if mode != 0o700:
                    script.answers[2, os.W_OK] = (-1, errno.EACCES)
            result, trace = self.sample(profile)
            trace.walks[0][-1][0] = 0o40000 | mode
            if mode != 0o700:
                trace.calls[-1][1:] = [-1, errno.EACCES]
            if mode == 0o100:
                trace.calls[-2][1:] = [-1, errno.EACCES]
            observe.control(case, result.observation, trace)
            trace.calls[-1][1:] = [-1, errno.EPERM]
            with self.assertRaises(c.Failed):
                observe.control(case, result.observation, trace)

    def test_ancestor_denial_insufficient(self):
        result, trace = self.sample()
        trace.walks[0][-1][0] = 0o40500
        with self.assertRaises(c.Failed):
            observe.control("A3.deny", result.observation, trace)
        trace.access_indices[-1] = 1
        with self.assertRaises(c.Failed):
            observe.control("A3.deny", result.observation, trace)

    def test_unexplained_closed(self):
        with self.assertRaises(ValueError):
            matrix.select("D4.unexplained", "V", "collector")

    def test_missing_filter_proof(self):
        proof = Proofs()
        proof.setUp()
        proof.p["case"] = "A3.deny"
        with self.assertRaises(c.Blocked):
            c.compare_proofs(proof.p, proof.proofs)

    def test_no_trace_reads_under_pressure(self):
        trace = observe.Trace(Path("/example"), None, pressure=True)
        with patch.object(observe.linux_storage._Linux, "open_path", return_value=7), \
                patch.object(observe, "descriptor") as descriptor:
            self.assertEqual(trace.open_path("/", None), 7)
            descriptor.assert_not_called()
            self.assertFalse(trace.exhaustion)

    def test_trace_emfile_blocks(self):
        trace = observe.Trace(Path("/example"), None)
        with patch.object(observe.linux_storage._Linux, "open_path", return_value=7), \
                patch.object(observe.linux_storage._Linux, "close"), \
                patch.object(observe, "descriptor", side_effect=OSError(errno.EMFILE, "private")):
            with self.assertRaises(c.Blocked):
                trace.open_path("/", None)
            self.assertFalse(trace.exhaustion)
            self.assertFalse(trace.live)

    def test_application_emfile_required(self):
        result, trace = self.sample(lambda s: s.errors.update(sample=OSError(errno.EIO, "private")))
        trace.pressure = True
        with self.assertRaises(c.Blocked):
            observe.evaluate("F4.pressure", result, trace, {})

        def open_path():
            raise OSError(errno.EMFILE, "private")

        with self.assertRaises(OSError):
            trace.application_open(open_path)
        self.assertEqual(trace.exhaustion, ["open_path"])

    def test_walk_length_both_directions(self):
        result, trace = self.sample()
        parts = result.observation.directory.evidence.components
        for delta in (-1, 1):
            w = trace.walks[0]
            with self.assertRaises(c.Failed):
                observe.compare_components(parts, w[:len(w)+delta] + w[:max(delta, 0)],
                                           result.observation.policy.archive_directory, "C1.valid")

    def test_terminal_obstruction(self):
        from uci_monitor.directory_safety import ComponentStatus, DirectoryComponent
        result, trace = self.sample()
        parts = result.observation.directory.evidence.components
        for status in (ComponentStatus.MISSING, ComponentStatus.INACCESSIBLE):
            chain = (*parts[:-1], DirectoryComponent(parts[-1].path, status))
            observe.compare_components(chain, trace.walks[0][:-1], parts[-1].path, "C2." + status.value)
            with self.assertRaises(c.Failed):
                observe.compare_components(chain, trace.walks[0], parts[-1].path, "C2." + status.value)

    def test_conversion_evidence(self):
        result, trace = self.sample()
        with self.assertRaises(c.Failed):
            observe.evaluate("A2.directory", result, trace, {})
        trace.conversions = [(i, 2, w[-1], w[-1]) for i, w in enumerate(trace.walks, 1)]
        observe.evaluate("A2.directory", result, trace, {})
        trace.conversions[-1] = (2, 2, trace.walks[1][-1], trace.walks[1][0])
        with self.assertRaises(c.Failed):
            observe.evaluate("A2.directory", result, trace, {})

    def test_quiet_repeats(self):
        facts = dict(before=[], checks=[])
        for i in range(3):
            result, trace = self.sample()
            trace.uuid = [[0, 17, 16, result.observation.identity.evidence.uuid.value]]
            trace.samples = [[i]]
            if i == 2:
                trace.walks[0][-1][4] += 1
                with self.assertRaises(c.Failed):
                    observe.compare_stable(facts, result.observation, trace, [])
            else:
                observe.compare_stable(facts, result.observation, trace, [])
        self.assertEqual(len(facts["stable_samples"]), 3)

    def test_churn_incoherent(self):
        result, trace = self.sample(lambda s: s.errors.update(sample=OSError(errno.EIO, "private")))
        with self.assertRaises(c.Failed) as exc:
            observe.compare_stable(dict(before=[]), result.observation, trace, [])
        self.assertEqual(exc.exception.checkpoint, "stable.coherence")

    def test_churn_wrong_uuid(self):
        result, trace = self.sample()
        trace.uuid = [[0, 17, 16, str(UUID(int=4))]]
        with self.assertRaises(c.Failed) as exc:
            observe.compare_stable(dict(before=[]), result.observation, trace, [])
        self.assertEqual(exc.exception.checkpoint, "stable.storage")

    def test_churn_changed_topology(self):
        result, trace = self.sample()
        with self.assertRaises(c.Failed):
            observe.compare_stable(dict(before=[]), result.observation, trace, [1])


class B2Evidence(unittest.TestCase):
    path = c.ROOT / "sample/parent/leaf"
    mount_options = "rw,nosuid,nodev,noexec,relatime"
    super_options = "rw,size=1024k,inode64"

    def setUp(self):
        self.p = ticket("B2.wrong-type")
        self.policy = observe.DeploymentPolicy(self.path, self.path, "ext4",
                                               self.p["a"]["uuid"], 1, 1)

    def capture(self, super_options=None, device="0:12", repeated=False):
        line = (f"19 80 {device} / {self.path} {self.mount_options} - tmpfs tmpfs "
                f"{super_options or self.super_options}\n")
        # A different row at the same path cannot choose the visible mount.
        table = line.replace("19 80", "99 80") + line * (2 if repeated else 1)
        facts = dict(namespace=dict(mnt=6))
        with patch.object(observe, "os") as ops, \
                patch.object(observe, "mount_id", return_value=19) as mid, \
                patch.object(Path, "read_text", return_value=table):
            ops.O_RDONLY, ops.O_DIRECTORY, ops.O_NOFOLLOW = os.O_RDONLY, os.O_DIRECTORY, os.O_NOFOLLOW
            ops.open.return_value = 33
            ops.major.return_value, ops.minor.return_value = 0, 12
            ops.fstat.return_value = Mock(st_dev=12, st_ino=1)
            ops.stat.return_value = Mock(st_ino=6)
            ops.fstatvfs.return_value = Mock(f_blocks=256, f_frsize=4096, f_bavail=12, f_bfree=32)
            try:
                observe.b2_evidence(self.p["case"], self.policy, facts)
            finally:
                ops.close.assert_called_once_with(33)
            mid.assert_called_once_with(33)
            ops.fstatvfs.assert_called_once_with(33)
        row = [len(self.path.parts), 19, 80, "0:12", "/", "tmpfs"]
        facts.update(before=[row + ["rw", "rw"]], after=[row + ["rw", "rw"]])
        return json.loads(json.dumps(dict(observations=facts, layers=[dict(mounted=[row, 12, 1])])))

    def test_effective_policy_and_mount(self):
        record = self.capture()
        observations = record["observations"]
        t = observations["tmpfs"]
        self.assertEqual(t["options"], self.mount_options.split(","))
        self.assertEqual(t["super_options"], self.super_options.split(","))
        self.assertEqual(t["size_bytes"], 1048576)
        self.assertEqual(t["blocks"] * t["fragment_bytes"], 1048576)
        fixtures.verify_b2(self.p, record)
        with tempfile.TemporaryDirectory() as d:
            pin = c.publish(Path(d), "private.json", record)
            raw = (Path(d) / "private.json").read_bytes()
            self.assertEqual(c.digest(raw), pin)
            fixtures.verify_b2(self.p, json.loads(raw))

    def test_uuid_is_policy_value_and_must_match_ticket(self):
        for case, expected in (("wrong-uuid", "b"), ("other-volume", "a"), ("sub-bind", "a")):
            p = ticket("B2." + case)
            for disk in ("a", "b"):
                with self.subTest(case=case, disk=disk), patch.object(os, "open") as opened:
                    policy = replace(self.policy, filesystem_uuid=p[disk]["uuid"])
                    obs = {}
                    observe.b2_evidence(p["case"], policy, obs)
                    opened.assert_not_called()
                    self.assertEqual(obs, {"policy_uuid": policy.filesystem_uuid})
                    if disk == expected:
                        fixtures.verify_b2(p, dict(observations=obs))
                    else:
                        with self.assertRaises(c.Failed):
                            fixtures.verify_b2(p, dict(observations=obs))

    def test_capture_precedes_acquisition_and_uses_same_policy(self):
        p = ticket("B2.wrong-uuid")
        evidence = {}
        seen = []

        def acquire(policy, *args, **kwargs):
            self.assertEqual(evidence["policy_uuid"], policy.filesystem_uuid)
            self.assertEqual(policy.filesystem_uuid, p["b"]["uuid"])
            seen.append(policy)

        def assess(policy, *args):
            self.assertIs(policy, seen[0])
            raise StopIteration

        rows = [(1, 7, 5, "9:1", "/", "ext4", "rw", "rw")]
        with patch.object(observe, "credentials", return_value={}), \
                patch.object(observe, "mount", return_value=rows), \
                patch.object(observe, "counts", return_value=(0, 1)), \
                patch.object(observe, "os", stat=Mock(return_value=Mock(st_ino=6))), \
                patch.object(observe.platform, "libc_ver", return_value=("", "")), \
                patch.object(observe.linux_storage, "acquire_storage_observation", acquire), \
                patch.object(observe, "assess_storage", assess), self.assertRaises(StopIteration):
            observe.observe(p, self.path, None, float("inf"),
                            dict(source="a", mounts=rows), evidence)

    def test_disagreeing_mount_or_namespace(self):
        for field, bad in (("namespace", 4), ("mount_id", 99), ("parent_id", 19),
                           ("device", "0:23"), ("inode", 2), ("st_dev", 23),
                           ("root", "/sub"), ("mountpoint", "/"), ("filesystem", "ext4")):
            with self.subTest(field=field), self.assertRaises(c.Failed):
                record = self.capture()
                record["observations"]["tmpfs"][field] = bad
                fixtures.verify_b2(self.p, record)

    def test_restrictive_flags_are_per_mount(self):
        for flag in ("nosuid", "nodev", "noexec"):
            with self.subTest(flag=flag), self.assertRaises(c.Failed):
                record = self.capture(self.super_options + "," + flag)
                t = record["observations"]["tmpfs"]
                t["options"].remove(flag)
                fixtures.verify_b2(self.p, record)

    def test_limit_and_measurement_must_both_match(self):
        for field, value in (("blocks", 255), ("fragment_bytes", 8192), ("size_bytes", 0),
                             ("super_options", ["rw", "size=512k"])):
            with self.subTest(field=field), self.assertRaises(c.Failed):
                record = self.capture()
                record["observations"]["tmpfs"][field] = value
                fixtures.verify_b2(self.p, record)
        record = self.capture("rw,size=2m")
        record["observations"]["tmpfs"]["blocks"] = 512
        with self.assertRaises(c.Failed):
            fixtures.verify_b2(self.p, record)

    def test_ambiguous_or_incomplete_capture_closes_descriptor(self):
        for args in (dict(repeated=True), dict(device="0:99"), dict(super_options="rw"),
                     dict(super_options="rw,size=1m,size=2m"), dict(super_options="rw,size=1%")):
            with self.subTest(args=args), self.assertRaises(c.Blocked):
                self.capture(**args)


class Churn(unittest.TestCase):
    def simulate(self, fault=None):
        self.p = p = ticket("B5.churn")
        path = c.ROOT / p["run"] / "parent" / "leaf"
        n = len(path.parts)
        root = [1, 50, 4, "9:1", "/", "ext4"]
        leaf = [n, 37, 50, "9:2", "/", "ext4"]
        other = [n-1, 10, 50, "9:3", "/", "ext4"]
        sysdev, a, b = (os.makedev(9, i) for i in (1, 2, 3))
        covered = [root, sysdev, 77]
        mounted = [other, b, 2]
        topology = [root + ["rw", "rw"], leaf + ["rw", "rw"]]
        facts = dict(maps={}, namespace={"mnt": 6}, tid=observe.threading.get_native_id(),
                     before=topology, after=topology, observed_topology=topology)
        held = False

        def exchange():
            nonlocal held
            held = True

        trace = observe.ChurnTrace(path, exchange, p, facts)
        fds = [list(range(start, start+n)) for start in (10, 30)]
        objects = [[0o40755, 0, 0, sysdev, i+2, 50] for i in range(n-1)]
        objects.append([0o40700, 1001, 1002, a, 2, 37])
        table = dict(zip(fds[0] + fds[1], objects * 2))
        table[19] = table[39] = objects[-1]
        calls = [[], []]

        def probe(fd, mode):
            self.assertIn(fd, fds[held])
            calls[held].append((fd, mode))
            if held and fault == "interrupt":
                raise InterruptedError()
            if held and fault == "access":
                return 0, 0
            return (-1, errno.EACCES) if mode == os.W_OK and fd != fds[held][-1] else (0, 0)

        def sibling(target):
            self.assertEqual(target, path.parent.parent / "other")
            return mounted if held and fault != "unchanged" else covered

        provider = observe.linux_storage._Linux
        with contextlib.ExitStack() as stack:
            mock = lambda *args, **kw: stack.enter_context(patch.object(*args, **kw))
            mock(observe, "credentials", return_value={})
            mock(observe, "descriptor", side_effect=table.__getitem__)
            mock(fixtures, "visible", side_effect=sibling)
            mock(provider, "open_path", side_effect=fds[0] + fds[1])
            mock(provider, "get_uuid", return_value=0)
            mock(provider, "bind", return_value=probe)
            mock(observe.os, "fstat")
            close = mock(provider, "close")
            try:
                for j, group in enumerate(fds):
                    parent = None
                    for part in path.parts:
                        parent = trace.open_path(part, parent)
                    trace.get_uuid(trace.own((19, 39)[j]), bytes([16]) + UUID(int=2).bytes)
                    if not j:
                        call = trace.bind()
                        for fd in group:
                            for mode in ([1, 4, 2] if fd == parent else [1, 2]):
                                call(fd, mode)
            finally:
                close.assert_not_called()
                owned = set(trace.live)
                for fd in owned:
                    trace.close(fd)
                self.assertEqual(close.call_count, len(owned))
                self.assertFalse(trace.live)
        self.assertEqual(len(calls[0]), len(calls[1]))
        self.assertEqual(len(trace.calls), len(calls[0]))
        facts.update(walks=trace.walks, access=trace.calls, indices=trace.access_indices, uuid=trace.uuid)
        record = dict(observations=facts, barrier=["W0", "change", "held", "W1-finalized"],
                      layers=[dict(mounted=[leaf, a, 2]), dict(covered=covered, mounted=mounted)])
        return json.loads(json.dumps(record))

    def test_borrowed_windows(self):
        record = self.simulate()
        fixtures.verify_churn(self.p, record)

    def test_interrupted_borrow(self):
        with self.assertRaises(InterruptedError):
            self.simulate("interrupt")

    def test_changed_access(self):
        with self.assertRaises(c.Failed):
            self.simulate("access")

    def test_no_transition(self):
        with self.assertRaises(c.Failed):
            self.simulate("unchanged")

    def test_ack(self):
        for ack, before, after in ((b"held", [], []), (b"", [], []), (b"change", [], []),
                                   (b"held", [1], []), (b"held", [], [1])):
            sock = Mock()
            sock.recv.return_value = ack
            with self.subTest(ack=ack, before=before, after=after), patch.object(
                    fixtures, "readable", side_effect=[(before,), (after,)]):
                if ack == b"held" and not before and not after:
                    fixtures.churn_exchange(sock)
                    sock.send.assert_called_once_with(b"change")
                else:
                    with self.assertRaises(c.Blocked):
                        fixtures.churn_exchange(sock)

    def test_bad_barriers(self):
        record = self.simulate()
        for seq in (["W0", "change", "W1-finalized"], ["W0", "held", "change", "W1-finalized"],
                    ["W0", "change", "held", "held", "W1-finalized"]):
            with self.assertRaises(c.Failed):
                fixtures.verify_churn(self.p, dict(record, barrier=seq))

    def test_bad_associations(self):
        for key, value in (("origin", "application"), ("namespace", 4), ("uid", 0),
                           ("tid", -1), ("indices", []), ("access", []), ("walk", []),
                           ("sibling", None)):
            record = self.simulate()
            record["observations"]["churn"]["W1"][key] = value
            with self.subTest(key=key), self.assertRaises(c.Failed):
                fixtures.verify_churn(self.p, record)

    def test_substituted_object_or_mount(self):
        for field in ("inode", "mid", "device", "target"):
            record = self.simulate()
            windows = record["observations"]["churn"]
            if field == "inode":
                windows["W1"]["walk"][-1][4] += 1
            elif field == "target":
                windows["target"] += "/leaf"
            else:
                for item in (windows["W1"]["sibling"], record["layers"][1]["mounted"]):
                    item[0][1 if field == "mid" else 3] = 37 if field == "mid" else "9:2"
            with self.subTest(field=field), self.assertRaises(c.Failed):
                fixtures.verify_churn(self.p, record)

    def test_sibling_fd_cleanup(self):
        with patch.object(fixtures, "os") as api:
            api.O_PATH = api.O_DIRECTORY = api.O_NOFOLLOW = 1
            api.open.return_value = 88
            api.fstat.side_effect = InterruptedError()
            with self.assertRaises(InterruptedError):
                fixtures.visible(Path("/mock"))
            api.close.assert_called_once_with(88)


class E3Evidence(unittest.TestCase):
    def capture(self, mount, superblock):
        from tests.test_linux_storage import Script, POLICY, EXPECTED, Role, ROOT, DATA
        script = Script()
        script.flags = int("ro" in (mount, superblock))
        script.tables = [ROOT + DATA.replace("rw", mount, 1).replace("fake rw", "fake " + superblock)] * 4
        trace = observe.Trace(POLICY.archive_directory, None)
        with patch.object(observe.linux_storage._Linux, "sample", side_effect=script.sample) as sample:
            script.sample = trace.sample
            obs = observe.linux_storage.acquire_storage_observation(
                POLICY, Role.COLLECTOR, EXPECTED, operations=script)
            facts = {}
            observe.retain_e3(facts, obs, trace)
            sample.assert_called_once_with(3)
        self.assertFalse(script.handles)
        return facts["e3"], trace, obs

    def record(self, case="E3.writable", flags=("rw", "rw")):
        from tests.test_linux_storage import VALUE
        sample, trace, _ = self.capture(*flags)
        p = ticket(case)
        p["a"].update(device="8:2", uuid=VALUE)
        p["namespace"] = 1
        root = [1, 10, 1, "8:1", "/", "ext4", "rw", "rw"]
        leaf = [7, 20, 10, "8:2", "/", "ext4", *flags]
        dev = os.makedev(8, 2)
        walk = [[0o40755, 0, 0, os.makedev(8, 1), i+2, 10] for i in range(6)]
        walk.append([0o40700, p["uid"], p["gid"], dev, 2, 20])
        obs = dict(e3=sample, capacity=trace.samples, iteration=1, cycles=1, walks=[walk, walk],
                   before=[root, leaf], after=[root, leaf], namespace={"mnt": 1},
                   uuid=[[0, 17, 16, VALUE]] * 2)
        return p, dict(observations=json.loads(json.dumps(obs)),
                       reference=dict(source="a", valid=True, mounts=[tuple(root), tuple(leaf)]),
                       layers=[dict(mounted=(tuple(leaf[:6]), dev, 2))])

    def test_same_counters_distinct_flags(self):
        writable, bind, superblock = [self.capture(*flags)[0] for flags in
                                      (("rw", "rw"), ("ro", "rw"), ("rw", "ro"))]
        self.assertIs(writable.pop("read_only"), False)
        self.assertIs(bind.pop("read_only"), True)
        self.assertIs(superblock.pop("read_only"), True)
        self.assertEqual(writable, bind)
        self.assertEqual(bind, superblock)
        self.assertEqual(writable["counters"], [4096, 100, 90, 80, 50, 40, 30])

    def test_effective_flags(self):
        for case, flags in (("writable", ("rw", "rw")), ("bind-ro", ("ro", "rw")),
                            ("super-ro", ("rw", "ro")), ("super-ro", ("ro", "ro"))):
            with self.subTest(case=case, flags=flags):
                fixtures.verify_e3(*self.record("E3." + case, flags))

    def test_wrong_variant(self):
        for case, flags in (("writable", ("ro", "rw")), ("bind-ro", ("rw", "ro")),
                            ("super-ro", ("ro", "rw"))):
            with self.subTest(case=case), self.assertRaises(c.Failed):
                fixtures.verify_e3(*self.record("E3." + case, flags))

    def test_read_only_cannot_report_writable(self):
        for case, flags in (("bind-ro", ("ro", "rw")), ("super-ro", ("rw", "ro"))):
            p, record = self.record("E3." + case, flags)
            record["observations"]["e3"]["read_only"] = False
            with self.subTest(case=case), self.assertRaises(c.Failed):
                fixtures.verify_e3(p, record)

    def test_missing_or_not_boolean(self):
        p, record = self.record()
        sample = record["observations"]["e3"]
        del sample["read_only"]
        with self.assertRaises(c.Failed):
            fixtures.verify_e3(p, record)
        for value in (True, 0, None, "false"):
            sample["read_only"] = value
            with self.subTest(value=value), self.assertRaises(c.Failed):
                fixtures.verify_e3(p, record)
        del record["observations"]["e3"]
        with self.assertRaises(c.Blocked):
            fixtures.verify_e3(p, record)

    def test_wrong_sample_association(self):
        for key, value in (("counters", [1]*7), ("window", "W1"), ("sample_index", 1),
                           ("namespace", 4), ("mount_id", 10), ("inode", 44),
                           ("device", "8:1"), ("uuid", str(UUID(int=7)))):
            p, record = self.record()
            record["observations"]["e3"][key] = value
            with self.subTest(key=key), self.assertRaises(c.Failed):
                fixtures.verify_e3(p, record)

    def test_independent_mount_and_walk(self):
        p, record = self.record()
        record["observations"]["before"][-1][-2] = "ro"
        with self.assertRaises(c.Failed):
            fixtures.verify_e3(p, record)
        p, record = self.record()
        record["observations"]["walks"][1][-1][-1] = 30
        with self.assertRaises(c.Failed):
            fixtures.verify_e3(p, record)

    def test_foreign_walk_and_duplicate_sample(self):
        _, trace, obs = self.capture("rw", "rw")
        _, _, other = self.capture("rw", "rw")
        with self.assertRaises(c.Failed):
            observe.retain_e3({}, Mock(capacity=other.capacity, directory=obs.directory,
                                      identity=obs.identity), trace)
        trace.samples *= 2
        with self.assertRaises(c.Failed):
            observe.retain_e3({}, obs, trace)


class Retention(unittest.TestCase):
    def acquisition(self, case):
        """Run the real coordinator and assessment against scripted Linux operations."""
        from tests.test_linux_storage import Script, EXPECTED, ROOT, DATA, VALUE
        p = ticket(case)
        p.update(namespace=1, uid=EXPECTED.uid, gid=EXPECTED.gid)
        p["a"].update(device="8:2", uuid=VALUE)
        p["b"]["device"] = "8:3"
        path = c.ROOT / p["run"] / "parent" / "leaf"
        s = Script()
        prefix = case == "G4.prefix"
        for sample in s.samples:
            sample.docs = [b.replace(b"Groups: 8 7 8", b"Groups:") for b in sample.docs]
        for start in (0, 10):
            for i in range(8):
                if i < 6:
                    mode = 0o40775 if prefix and i == 5 else 0o40755
                    s.metadata[start+i] = (mode, 0, 0, (8, 1), i+2)
                    s.mounts[start+i] = 10
                    s.answers[i, os.W_OK] = (-1, errno.EACCES)
                else:
                    s.metadata[start+i] = (0o40700, p["uid"], p["gid"], (8, 2), 2)
                    s.mounts[start+i] = 20
        readonly = case == "G3.wrong"
        s.flags = int(readonly)
        data = DATA.replace("/example/data", str(path))
        remount = data.replace("rw", "ro", 1)
        initial = ROOT + (remount if readonly else data)
        final = initial
        if case == "F2.object":
            initial = final = ROOT
            for fd in (6, 7, 16, 17):
                s.metadata[fd] = (0o40700, p["uid"], p["gid"], (8, 1), 8 + fd//10)
                s.mounts[fd] = 10
            s.uuids = [p["system"]["uuid"]] * 2
        if case == "F2.mount":
            for fd in (16, 17):
                s.metadata[fd] = (0o40755, 0, 0, (8, 3), 2)
                s.mounts[fd] = 21
        if prefix or case == "F2.mount":
            final += data.replace("20 10 8:2", "21 20 8:3")
        if case in ("G3.disputed", "F2.restriction"):
            final = ROOT + remount
        if case == "G3.absent":
            initial = final = ROOT
            for fd in (6, 7, 16, 17):
                s.metadata[fd] = (0o40755, 0, 0, (8, 1), 8)
                s.mounts[fd] = 10
            s.answers[6, os.W_OK] = (-1, errno.EACCES)
            s.uuids = [p["system"]["uuid"]] * 2
        s.tables = [initial]*2 + [final]*2
        row = [7, 20, 10, "8:2", "/", "ext4"]
        before = [[1, 10, 1, "8:1", "/", "ext4", "rw", "rw"],
                  row + ["ro" if readonly else "rw", "rw"]]
        after = before
        layers = [dict(mounted=[row, os.makedev(8, 2), 2])]
        if case in ("G3.absent", "F2.object"):
            before = after = before[:1]
            layers = []
        if prefix or case == "F2.mount":
            upper = [7, 21, 20, "8:3", "/", "ext4"]
            after = before + [upper + ["rw", "rw"]]
            layers.append(dict(covered=layers[0]["mounted"], mounted=[upper, os.makedev(8, 3), 2]))
        if case in ("G3.disputed", "F2.restriction"):
            after = [before[0], row + ["ro", "rw"]]
        facts = {}
        ref = dict(source="a", mounts=before, valid=case.startswith("D1."))
        original = observe.linux_storage.acquire_storage_observation

        def acquire(policy, role, expected, operations):
            if case in ("G2.invalid", "G3.wrong"):
                self.assertEqual(facts["policy_uuid"], policy.filesystem_uuid)
            if case.startswith("D1."):
                self.assertEqual(facts["expected_identity"]["uid"], expected.uid)
            with patch.object(observe.linux_storage._Linux, "get_uuid", side_effect=s.get_uuid), \
                    patch.object(observe.linux_storage._Linux, "sample", side_effect=s.sample), \
                    patch.object(observe.os, "fstat"):
                s.get_uuid, s.sample = operations.get_uuid, operations.sample
                result = original(policy, role, expected, operations=s)
            self.assertFalse(s.handles)
            for start in (0, 10):
                operations.walks.append([[*s.metadata[j][:3], os.makedev(*s.metadata[j][3]),
                                          s.metadata[j][4], s.mounts[j]]
                                         for j in range(start, start + (6 if prefix else 7))])
            if case in fixtures.transitions.CASES:
                operations.access_indices = [fd for fd, mode in s.calls]
                if not prefix:
                    operations.conversions = [[n, len(w)-1, w[-1], w[-1]]
                                              for n, w in enumerate(operations.walks, 1)]
                operations.peak = max(n for kind, n in s.events if kind == "credentials")
            operations.calls = [[m, *s.answers.get((fd, m), (0, 0))] for fd, m in s.calls]
            return result

        with patch.object(observe, "credentials", return_value={k: ["0", "0", "4294967295"]
                                                                for k in ("uid", "gid")}), \
                patch.object(observe, "mount", side_effect=[before, after]), \
                patch.object(observe, "counts", return_value=(4, 1)), \
                patch.object(observe, "os", wraps=os) as api, \
                patch.object(observe.threading, "get_native_id", return_value=71), \
                patch.object(observe.linux_storage, "acquire_storage_observation", acquire):
            api.stat.side_effect = lambda name: Mock(st_dev=4, st_ino=2 if name.endswith("user") else 1)
            api.getuid.return_value, api.getgid.return_value = p["uid"], p["gid"]
            api.X_OK, api.R_OK, api.W_OK = os.X_OK, os.R_OK, os.W_OK
            observe.observe(p, path, Mock() if case in fixtures.CHANGES else None, float("inf"), ref, facts)
        if case in fixtures.transitions.CASES:
            facts["kernel"] = fixtures.transitions.kernel.KERNEL
        return p, dict(observations=json.loads(json.dumps(facts)), reference=ref, layers=layers,
                       barrier=["W0", "change", "held", "W1-finalized"])

    def test_mismatches(self):
        for case in ("G2.invalid", "G3.wrong"):
            p, record = self.acquisition(case)
            fixtures.verify_mismatch(p, record)
            obs = record["observations"]
            if case == "G3.wrong":
                fixtures.verify_e3(p, record)
                self.assertIs(obs["e3"]["read_only"], True)
                self.assertEqual(obs["assessed_capacity"], "unavailable")
                obs["checks"].append("filesystem_read_only: blocked")
                with self.assertRaises(c.Failed):
                    fixtures.verify_mismatch(p, record)
                obs["checks"].pop()
            for field, value in (("policy_uuid", p["a"]["uuid"]), ("uuid", [])):
                with self.subTest(case=case, field=field), self.assertRaises(c.Failed):
                    fixtures.verify_mismatch(p, dict(record, observations=dict(obs, **{field: value})))

    def test_g3_flags(self):
        for variant, flags in (("writable", ("rw", "rw")), ("bind-ro", ("ro", "rw")),
                               ("super-ro", ("rw", "ro"))):
            p, record = E3Evidence().record("G3." + variant, flags)
            fixtures.verify_e3(p, record)
            record["observations"]["e3"]["read_only"] = variant == "writable"
            with self.assertRaises(c.Failed):
                fixtures.verify_e3(p, record)

    def test_no_discarded_sample(self):
        for case in ("G3.disputed", "G3.absent"):
            with self.subTest(case=case):
                _, record = self.acquisition(case)
                facts = record["observations"]
                self.assertNotIn("capacity", facts)
                self.assertNotIn("e3", facts)

    def test_service_profile(self):
        for case in ("D1.profile", "D1.mismatch"):
            p, record = self.acquisition(case)
            obs = record["observations"]
            fixtures.verify_profile(p, obs)
            for field in ("expected_identity", "actual_identity"):
                wrong = dict(obs[field], supplementary_gids=[77])
                with self.assertRaises(c.Failed):
                    fixtures.verify_profile(p, dict(obs, **{field: wrong}))
            obs["expected_identity"]["uid"] += 1
            with self.assertRaises(c.Failed):
                fixtures.verify_profile(p, obs)

    def test_prefix_projection(self):
        p, record = self.acquisition("G4.prefix")
        fixtures.verify_prefix(p, record)
        prefix = record["observations"]["ancestors"]
        self.assertEqual(len(prefix), 6)
        for field, value in (("access", {}), ("path", "/wrong"), ("object", [])):
            old = prefix[-1][field]
            prefix[-1][field] = value
            with self.assertRaises(c.Failed):
                fixtures.verify_prefix(p, record)
            prefix[-1][field] = old
        record["layers"][-1]["mounted"][0][1] += 1
        with self.assertRaises(c.Failed):
            fixtures.verify_prefix(p, record)

    def test_cycle_count_failure(self):
        facts = {"iteration": 918}
        with patch.object(observe, "counts", return_value=(5, 1)) as counts:
            with self.assertRaises(c.Failed):
                observe.check_counts("F4.cycles", facts, (4, 1), "iteration")
            counts.assert_called_once_with()
        self.assertEqual(facts["cycle_counts"], dict(stage="iteration", iteration=918,
                                                    baseline=(4, 1), observed=(5, 1)))

    def test_bounded_cycle_counts(self):
        facts = {}
        with patch.object(observe, "counts", return_value=(4, 1)) as counts:
            for i in range(1, 1001):
                facts["iteration"] = i
                observe.check_counts("F4.cycles", facts, (4, 1), "iteration")
            observe.check_counts("F4.cycles", facts, (4, 1), "final")
            self.assertEqual(counts.call_count, 1001)
        self.assertEqual(facts["cycle_counts"]["iteration"], 1000)
        self.assertEqual(facts["cycle_counts"]["stage"], "final")
        self.assertLess(len(json.dumps(facts)), 200)

    def allocation(self):
        p = ticket("F1.allocation")
        dev = os.makedev(9, 2)
        actor = fixtures.Fixture()
        actor.case, actor.run_id, actor.path = p["case"], p["run"], Path("/mock")
        actor.before = {fixtures.A: (dev, 2), fixtures.B: (os.makedev(9, 3), 2)}
        def identity(path):
            return actor.before.get(path, (dev, 71))
        with patch.object(fixtures, "identity", side_effect=identity), \
                patch.object(fixtures, "mount", return_value=[]), \
                patch.object(fixtures, "os") as api, patch.object(Path, "open") as opened, \
                patch.object(Path, "unlink") as unlink:
            api.fstat.return_value = Mock(st_dev=dev, st_ino=71, st_blocks=128, st_size=65536)
            actor.transition()
            opened.return_value.__enter__.return_value.write.assert_called_once_with(bytes(65536))
            api.fsync.assert_called_once()
            api.fstat.assert_called_once()
            unlink.assert_called_once()
            self.assertFalse(actor.created)
        return p, dict(allocation=actor.allocation, barrier=["W0", "change", "held", "W1-finalized"],
                       layers=[dict(mounted=([7, 20, 10, "9:2", "/", "ext4"], dev, 2))])

    def test_allocation_retention(self):
        p, record = self.allocation()
        with patch.object(Path, "lstat", side_effect=FileNotFoundError):
            fixtures.verify_allocation(p, record)
        self.assertTrue(record["allocation"]["absent_after_window"])
        with patch.object(Path, "lstat", return_value=Mock()), self.assertRaises(c.Failed):
            fixtures.verify_allocation(p, record)

    def test_allocation_association(self):
        p, record = self.allocation()
        for field, value in (("blocks", 0), ("descriptor", (0, 7)), ("synced", False),
                             ("before_unlink", (1, 1)), ("unlinked", False), ("name", "unknown")):
            item = dict(record["allocation"], **{field: value})
            with self.subTest(field=field), self.assertRaises(c.Failed):
                fixtures.verify_allocation(p, dict(record, allocation=item))


class BoundaryTests(unittest.TestCase):
    """No real sockets, mounts or native credentials."""
    def setUp(self):
        from . import boundary as b
        self.b = b
        self.sock = Mock()
        self.sock.send.side_effect = len
        self.now = 200_000_000
        self.end = self.now + 1_000_000_000
        self.clock = self.enterContext(patch.object(b.time, "monotonic_ns", return_value=self.now))

    def test_canonical_packets(self):
        b = self.b
        self.assertEqual(b.decode(b.encode({"ok": True})), {"ok": True})
        for raw in (b'', b'[]', b'{"a":1,"a":2}', b'{"a": 1}', b'{"a":NaN}', b'0'*8193):
            with self.subTest(raw=raw[:20]), self.assertRaises((ValueError, c.Blocked)):
                b.decode(raw)

    def test_transport(self):
        b = self.b
        for extra, flags in (([], b.socket.MSG_TRUNC), ([], b.socket.MSG_CTRUNC), ([1], 0)):
            self.sock.recvmsg.return_value = (b'{}', extra, flags, None)
            with self.assertRaises(c.Blocked):
                b.receive(self.sock, self.end)
        self.sock.send.side_effect = None
        self.sock.send.return_value = 1
        with self.assertRaises(c.Blocked):
            b.send(self.sock, {}, self.end)

    def test_credentials_and_birth(self):
        b = self.b
        with patch.object(b.socket, 'SO_PEERCRED', 17, create=True), patch.object(b, 'process') as proc:
            proc.return_value = [11, 22, 33]
            for pid, uid, gid in ((11, 0, 1), (11, 1, 0), (12, 0, 0)):
                self.sock.getsockopt.return_value = b.struct.pack("=iII", pid, uid, gid)
                with self.assertRaises(c.Blocked):
                    b.peer(self.sock, [11, 22, 33])
            self.sock.getsockopt.return_value = b.struct.pack("=iII", 11, 0, 0)
            b.peer(self.sock, [11, 22, 33])
            for expected in ([11, 21, 33], [11, 22, 34]):
                with self.assertRaises(c.Blocked):
                    b.peer(self.sock, expected)

    def test_endpoint(self):
        b = self.b
        path = b.endpoint("sample")
        def item(mode, uid=0):
            return Mock(st_dev=1, st_uid=uid, st_gid=0, st_ino=2, st_mode=mode)
        with patch.object(Path, 'resolve', return_value=path.parent), patch.object(Path, 'lstat') as stat:
            for mode, uid in ((0o140666, 0), (0o140600, 1), (0o100600, 0)):
                stat.side_effect = [item(0o40755), item(0o40700), item(mode, uid)]
                with self.assertRaises(c.Blocked):
                    b.endpoint_id(path)
            stat.side_effect = [item(0o40755), item(0o40700), item(0o140600)]
            self.assertEqual(b.endpoint_id(path), [2, 2])
        with self.assertRaises(c.Blocked):
            b.endpoint("../sample")

    def grant(self, request):
        return dict(kind="grant", request=c.digest(self.b.encode(request)), first=self.now-2,
                    last=self.now-1, expires=self.now+1, evidence="a"*64)

    def test_grant_binding_and_deadlines(self):
        b = self.b
        req = dict(domain=b.DOMAIN, nonce="fresh", direction="ro")
        grant = self.grant(req)
        def validate(g, r=req, end=self.end):
            return b.validate_grant(g, r, 0, end)
        self.assertEqual(validate(grant), self.now+1)
        for k, v in (("nonce", "old"), ("domain", "dry"), ("direction", "rw")):
            with self.assertRaises(c.Blocked):
                validate(grant, dict(req, **{k: v}))
        for k, v in (("extra", 0), ("first", True), ("last", self.now+1),
                     ("expires", self.now+b.GAP), ("first", self.now-b.AGE),
                     ("kind", "marker"), ("evidence", "bad")):
            with self.assertRaises(c.Blocked):
                validate(dict(grant, **{k: v}))
        with self.assertRaises(c.Blocked):
            validate(grant, end=self.now)

    def test_last_clock_read(self):
        b = self.b
        for expiry, end in ((self.now, self.end), (self.end, self.now)):
            receipt = {}
            with self.assertRaises(c.Blocked):
                b.mark_attempt(receipt, expiry, end)
            self.assertNotIn("dispatch", receipt)
        actor = self.actor()
        actor.transition("ro")
        self.assertEqual(self.run.call_args.args[0], ["/usr/bin/mount", "-n", "-o",
                                                     "remount,ro,nodev,nosuid,noexec", fixtures.A])

    def actor(self):
        b = self.b
        p = ticket("E3.super-ro")
        self.enterContext(patch.object(Path, "read_bytes", return_value=b"request"))
        self.enterContext(patch.object(Path, "read_text", return_value=""))
        self.enterContext(patch.object(b, "endpoint_id", return_value=[1, 2]))
        self.enterContext(patch.object(b, "process", side_effect=lambda pid: [pid, 1, p["namespace"]]))
        self.enterContext(patch.object(b, "peer"))
        self.enterContext(patch.object(b, "select", return_value=([], [], [])))
        connect = self.enterContext(patch.object(b.socket, "socket"))
        connect.return_value.__enter__.return_value = self.sock
        self.run = self.enterContext(patch.object(b.subprocess, "run"))
        def reply(sock, end):
            msg = b.decode(sock.send.call_args.args[0])
            if msg["kind"] == "request":
                grant = self.grant(msg)
                grant.update(first=self.now, last=self.now+1, expires=self.now+3)
                self.clock.return_value = self.now+2
                return grant
            self.now += 10
            self.clock.return_value = self.now
            return dict(kind="verified", result=c.digest(b.encode(msg)))
        self.receive = self.enterContext(patch.object(b, "receive", side_effect=reply))
        return b.Boundary(p, dict(request=c.digest(b"request"), layers=[]), self.end/1e9)

    def test_two_single_use_round_trips(self):
        actor = self.actor()
        actor.transition("ro")
        actor.record.update(phase="cleanup", execution="PASS", child_exit=0, observations={})
        actor.transition("rw")
        with self.assertRaises(c.Blocked):
            actor.transition("rw")
        self.assertEqual(self.run.call_count, 2)
        self.assertEqual(len(actor.record["boundaries"]), 2)

    def test_observer_failure(self):
        actor = self.actor()
        actor.transition("ro")
        actor.record.update(phase="cleanup", execution="PASS", child_exit=3)
        with self.assertRaises(c.Blocked):
            actor.transition("rw")
        self.run.assert_called_once()

    def test_no_replacement_grant(self):
        actor = self.actor()
        self.receive.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            actor.transition("ro")
        with self.assertRaises(c.Blocked):
            actor.transition("ro")
        self.run.assert_not_called()

    def test_failed_restore_consumed(self):
        actor = self.actor()
        actor.transition("ro")
        actor.record.update(phase="cleanup", execution="PASS", child_exit=0, observations={})
        self.run.side_effect = self.b.subprocess.CalledProcessError(32, "mount")
        with self.assertRaises(self.b.subprocess.CalledProcessError):
            actor.transition("rw")
        with self.assertRaises(c.Blocked):
            actor.transition("rw")
        self.assertEqual(actor.record["boundaries"][-1]["returncode"], 32)

    def test_absent_gate(self):
        with patch.object(Path, 'read_bytes', return_value=b'x'), patch.object(
                self.b, 'endpoint_id', side_effect=FileNotFoundError), self.assertRaises(FileNotFoundError):
            self.b.Boundary(ticket("G3.super-ro"), dict(request=c.digest(b'x')), 1)

    def test_unrelated_cases(self):
        self.assertEqual(set(self.b.CASES), {k for k in matrix.CASES if k.endswith(".super-ro")})

    def test_command_error_timestamp_before_call(self):
        actor = self.actor()
        def fail(*args, **kwargs):
            self.assertEqual(actor.record["boundaries"][0]["dispatch"], self.now+2)
            raise self.b.subprocess.CalledProcessError(32, "mount")
        self.run.side_effect = fail
        with self.assertRaises(self.b.subprocess.CalledProcessError):
            actor.transition("ro")
        result = self.b.decode(self.sock.send.call_args.args[0])
        self.assertEqual((result["status"], result["returncode"]), ("uncertain", 32))
        self.assertLessEqual(result["dispatch"], result["finished"])

    def test_command_timeout(self):
        actor = self.actor()
        self.run.side_effect = self.b.subprocess.TimeoutExpired("mount", 5)
        with self.assertRaises(self.b.subprocess.TimeoutExpired):
            actor.transition("ro")
        result = actor.record["boundaries"][0]
        self.assertEqual(result["error"], "TimeoutExpired")
        self.assertIn("dispatch", result)
        self.assertNotIn("returncode", result)

    def test_expired_preparation(self):
        actor = self.actor()
        self.clock.side_effect = [self.now, self.now, self.now, self.now+2, self.now+2,
                                  self.now+3, self.now+4, self.now+5]
        with self.assertRaises(c.Blocked) as error:
            actor.transition("ro")
        self.assertEqual(error.exception.checkpoint, "boundary.expired")
        self.assertNotIn("dispatch", actor.record["boundaries"][0])
        self.run.assert_not_called()

    def test_primary_failure_survives_transmission_failure(self):
        actor = self.actor()
        primary = self.b.subprocess.CalledProcessError(32, "mount")
        self.run.side_effect = primary
        def send(raw):
            if self.b.decode(raw)["kind"] == "result":
                raise BrokenPipeError
            return len(raw)
        self.sock.send.side_effect = send
        with self.assertRaises(type(primary)) as error:
            actor.transition("ro")
        self.assertIs(error.exception, primary)
        result = actor.record["boundaries"][0]
        self.assertEqual((result["secondary"], result["returncode"]), ("BrokenPipeError", 32))
        self.assertIn("dispatch", result)

    def test_domain_rejected_before_preparation(self):
        b = self.b
        for domain, kind in (("dry", "grant"), (b.DOMAIN, "inert"), ("dry", "inert")):
            request = dict(domain=domain, deadline=self.end)
            with patch.object(b, "prepare") as prepare, self.assertRaises(c.Blocked):
                b.dispatch(self.sock, request, dict(self.grant(request), kind=kind), 0, {})
            prepare.assert_not_called()


class FilterWitness(unittest.TestCase):
    """Synthetic provider traces and process identities. No filter installation."""

    def example(self, case, role, qualification):
        p = ticket(case)
        p.update(role=role, approval="qualification-only" if qualification else f"P/sample/{case}/{role}")
        pin = c.digest(fixtures.encode(p) if qualification else json.dumps(p).encode())
        record = dict(case=case, run=p["run"], runner=p["runner"], role=role, stable="coherent",
                      control={}, ancestry=[[21, [0, 0, 0]], [1, [0, 0, 0]]])
        record["qualification" if qualification else "request"] = pin
        for index, item in enumerate((record, record["control"])):
            name = "C1.valid" if index else case
            pid = 22 + index
            ns = dict(mnt=6, user=1, pid=8)
            pre = dict(child=[pid, 301, 6], parent=[21, 300, 6], namespace=ns,
                       relationship=[pid, pid, 21, 1, 1], state=[0, 0, 0])
            post = dict(pre, state=[0, 0, 0] if index else [2, 1, 0])
            w = dict(before=pre, after=post, binding=fixtures.filter_binding(p, pin, name))
            access = [[1, 0, 0], [2, -1, 13]] * 6 + [[1, 0, 0], [4, 0, 0], [2, 0, 0]]
            o = dict(tid=pid, namespace=ns, access=access, state="coherent", sample_errors=[],
                     checks=["storage_identity_valid", "capacity_valid"], capacity=[[4096, 80, 70, 60, 50, 40, 40]])
            if not index:
                o.update(state="incomplete", retry="operator")
                if name == "A5.filtered":
                    o.update(readiness="unknown", access=[[1, -1, 38]])
                    o["checks"].append("native_facility_unsupported")
                else:
                    o.update(readiness="blocked", sample_errors=[13], capacity=[],
                             checks=["storage_identity_valid", "archive_group_mismatch", "evidence_unavailable"])
            if qualification:
                o["sf"] = [pid, 21, pre["state"], post["state"], 13 if o["sample_errors"] else 0]
            item.update(expected=name, filter_observation=w, child_exit=0, observations=o)
        return p, pin, record

    def test_replay(self):
        for case in fixtures.FILTERS:
            for role in ("collector", "compressor"):
                for qualification in (False, True):
                    p, pin, record = self.example(case, role, qualification)
                    fixtures.verify_filters(p, pin, record)
                    changes = {
                        "before.state": [2, 1, 0], "after.child": [24, 301, 6],
                        "after.child.1": 302, "after.parent.0": 25, "after.parent.1": 310,
                        "after.relationship.2": 25, "after.relationship.3": 2,
                        "after.namespace.pid": 9, "after.namespace.mnt": 7, "after.namespace.user": 3,
                        "after.state.0": 0, "after.state.1": 2, "after.state.2": 5, "before.state.0": False,
                        "binding.ticket": "a"*64, "binding.target": [44, 38], "binding.runner": "a"*64,
                        "binding.role": "unknown", "binding.parameters": "b"*64,
                    }
                    for key, value in changes.items():
                        with self.subTest(case=case, role=role, qualification=qualification, key=key):
                            copy = json.loads(json.dumps(record))
                            obj = copy["filter_observation"]
                            *path, last = key.split(".")
                            for field in path:
                                obj = obj[field]
                            obj[int(last) if last.isdigit() else last] = value
                            with self.assertRaises(c.Blocked):
                                fixtures.verify_filters(p, pin, copy)
                    for failure in ("exit", "control", "errno", "tid", "absent", "provider", "assessment"):
                        copy = json.loads(json.dumps(record))
                        o = copy["observations"]
                        if failure == "exit":
                            copy["child_exit"] = 2
                        elif failure == "control":
                            copy["control"]["filter_observation"]["after"]["state"] = [2, 1, 0]
                        elif failure == "errno":
                            o["sample_errors"] = [22]
                        elif failure == "tid":
                            o["tid"] += 1
                        elif failure == "absent":
                            del copy["filter_observation"]["after"]
                        elif failure == "provider":
                            o["access"][-1][-1] = 22
                        else:
                            o["checks"] = []
                        with self.assertRaises((c.Blocked, KeyError)):
                            fixtures.verify_filters(p, pin, copy)

    def test_status(self):
        parent, child = [21, 300, 6], [22, 301, 6]
        status = ("Pid: 22\nTgid: 22\nPPid: 21\nThreads: 1\nNoNewPrivs: 1\n"
                  "Seccomp: 2\nSeccomp_filters: 1\nTracerPid: 0\n")
        with patch.object(fixtures, "process") as proc, patch.object(Path, "read_text") as read, \
                patch.object(Path, "stat", return_value=Mock(st_ino=6)):
            proc.side_effect = [child, child, parent]
            read.return_value = status
            self.assertEqual(fixtures.filter_snapshot(22, parent)["state"], [2, 1, 0])
            read.assert_called_once_with()
            for bad in (status + "Pid: 22\n", status.replace("PPid: 21", "PPid: 20"),
                        status.replace("Threads: 1", "Threads: 2"), status.split("TracerPid")[0], status):
                proc.side_effect = [child, [22, 302, 6], parent]
                read.return_value = bad
                with self.assertRaises((c.Blocked, KeyError)):
                    fixtures.filter_snapshot(22, parent)
            proc.side_effect = [child]
            read.side_effect = PermissionError
            with self.assertRaises(PermissionError):
                fixtures.filter_snapshot(22, parent)

    def test_channel(self):
        import time
        import socket
        import sys
        from concurrent.futures import ThreadPoolExecutor
        from .boundary import encode

        @contextlib.contextmanager
        def pair():
            # Darwin lacks Unix seqpacket. Each synthetic turn has one outstanding message.
            if sys.platform == "darwin":
                left, right = socket.socketpair()
                with left, right:
                    yield left, right
            else:
                with fixtures.channel() as sockets:
                    yield sockets

        for case in fixtures.FILTERS:
            for role in ("collector", "compressor"):
                p, _, record = self.example(case, role, False)
                for failure in ("", "early", "timeout", "order", "substitute"):
                    end = time.monotonic_ns() + 1_000_000_000
                    samples = record["filter_observation"]
                    after = dict(samples["after"])
                    if failure == "substitute":
                        after["child"] = [22, 400, 6]

                    def observer():
                        with b:
                            if failure == "order":
                                b.send(encode({"ready": "after"}))
                                return
                            fixtures.filter_pause(b, "before", end)
                            if failure != "early":
                                fixtures.filter_pause(b, "after", end)
                                b.send(b"{}")

                    with self.subTest(case=case, role=role, failure=failure), ThreadPoolExecutor(1) as pool, \
                            pair() as (a, b), patch.object(os, "waitpid", return_value=(22, 0)) as wait, \
                            patch.object(fixtures, "process", return_value=[21, 300, 6]), \
                            patch.object(fixtures, "filter_snapshot", side_effect=[samples["before"], after]):
                        w = {}
                        if failure != "timeout":
                            future = pool.submit(observer)
                        else:
                            end = time.monotonic_ns() + 10_000_000
                        if failure:
                            with self.assertRaises((c.Blocked, TimeoutError)):
                                fixtures.filter_exchange(a, 22, p, w, end)
                        else:
                            self.assertEqual(fixtures.filter_exchange(a, 22, p, w, end), (b"{}", 0))
                            future.result()
                            self.assertEqual(w, dict(before=samples["before"], after=after))
                        wait.assert_called_once_with(22, os.WNOHANG)
                        if failure == "substitute":
                            with self.assertRaises(c.Blocked):
                                future.result()
                        elif failure in ("early", "order"):
                            future.result()


class NamespaceEvidence(unittest.TestCase):
    """Synthetic mount tables only. Never open a real namespace or mount."""

    def example(self, case="D2.baseline", role="collector"):
        from . import mapping as m
        p = ticket(case)
        identity = 59002 if case == "F3.profile" else 59001
        p.update(role=role, approval=f"P/sample/{case}/{role}", uid=identity, gid=identity)
        for k, n in zip(("system", "a", "b"), (3, 17, 33)):
            p[k]["device"] = f"254:{n}"
        paths = list(map(str, m.targets(p)))
        maps = dict.fromkeys(("uid_map", "gid_map"), "0 0 4294967295\n")
        p.update({k: c.digest(v.encode()) for k, v in maps.items()})
        ns = dict(mnt=6, user=1, pid=42)
        rows = {"/proc": "31 11 0:22 / /proc rw,nosuid,nodev,noexec - proc proc rw\n"}
        ids = []
        for i, k in enumerate(("system", "a", "b", "a")):
            d = p[k]
            opts = "rw,relatime" if not i else "rw,nosuid,nodev,noexec,relatime"
            source = "/dev/" + d["node"] + ("1" if i else "3")
            rows[paths[i]] = (f"{11+i} {11 if i else 10} {d['device']} / {paths[i]} {opts}"
                              f" - ext4 {source} rw,errors=remount-ro\n")
            ids.append(([0o40700, identity, identity] if k == "a" else [0o40755, 0, 0])
                       + [65024 + int(d["device"].split(":")[1]), 2, 11+i])
        snap = dict(rows=rows, descriptors=ids, parent=51, maps=maps, namespace=ns)
        root, leaf = m.validate(p, snap)
        thread = dict(pid=52, tid=52, parent=51, uid=[identity]*4, gid=[identity]*4, namespace=ns)
        walk = [ids[0]]*6 + [ids[-1]]
        obs = dict(kernel=m.KERNEL, before=[root, leaf], after=[root, leaf], walks=[walk, walk],
                   conversions=[[j, 6, ids[-1], ids[-1]] for j in (1, 2)], tid=52, namespace=ns,
                   maps={k: maps[k+"_map"].split() for k in ("uid", "gid")}, thread_samples=[thread]*2)
        record = dict(observations=obs, layers=[dict(covered=[root[:6], 65027, 77],
                      mounted=[leaf[:6], 65041, 2])], observer_pid=52, mount_evidence=[snap]*2)
        return p, json.loads(json.dumps(record))

    def test_identical_before_unwind(self):
        from . import mapping as m
        for case in m.CASES:
            for role in ("collector", "compressor"):
                p, r = self.example(case, role)
                m.reconcile(p, r, 52)
                self.assertIn("errors=remount-ro", r["mount_evidence"][0]["rows"]["/"])

    def test_profile_rejects_predecessor_credentials(self):
        from . import mapping as m
        for role in ("collector", "compressor"):
            for key in ("uid", "gid"):
                with self.subTest(role=role, key=key):
                    p, record = self.example("F3.profile", role)
                    for sample in record["observations"]["thread_samples"]:
                        sample[key] = [59001] * 4
                    with self.assertRaises(c.Failed):
                        m.reconcile(p, record, 52)

    def test_mount_rejections(self):
        from . import mapping as m
        p, r = self.example()
        snap = r["mount_evidence"][0]
        for point, line in list(snap["rows"].items()):
            for bad in (line.replace(" rw,", " rw,idmapped,"), line + line,
                        line.rstrip(), line.replace(" rw,", " rw,unsupported,"), line.replace(" - ", " ")):
                with self.subTest(point=point, row=bad), patch.dict(snap["rows"], {point: bad}):
                    with self.assertRaises(c.Blocked):
                        m.validate(p, snap)
            with patch.dict(snap["rows"]):
                del snap["rows"][point]
                with self.assertRaises(c.Blocked):
                    m.validate(p, snap)

    def test_reject_substitution(self):
        from . import mapping as m
        for path in ("observer_pid", "mount_evidence 1 namespace mnt", "mount_evidence 0 descriptors 3 5",
                     "observations walks 1 6 4", "observations conversions 0 3 5", "layers 0 mounted 2",
                     "observations thread_samples 0 uid 1", "observations thread_samples 1 tid",
                     "observations thread_samples 1 parent", "observations namespace pid"):
            p, r = self.example()
            target = r
            for part in path.split():
                key = int(part) if part.isdigit() else part
                parent, target = target, target[key]
            parent[key] += 1
            with self.subTest(path=path), self.assertRaises((c.Blocked, c.Failed)):
                m.reconcile(p, r, 52)

    def test_unrelated_cases(self):
        from . import mapping as m
        self.assertEqual(set(m.CASES), {"D2.baseline", "F3.namespace", "F3.profile"})

    def test_parent_capture_closes_descriptors(self):
        from . import mapping as m
        p, r = self.example()
        expected = r["mount_evidence"][0]
        rows = "".join(expected["rows"].values()).encode()
        for raw in (rows, rows + rows, rows[:-1]):
            with patch.object(m, "os") as api, patch.object(m, "namespace", return_value=expected["namespace"]), \
                    patch.object(m, "descriptor", side_effect=expected["descriptors"] * 2), \
                    patch.object(Path, "samefile", return_value=True), \
                    patch.object(Path, "read_bytes", return_value=b"0 0 4294967295\n"), \
                    patch.object(Path, "open", return_value=io.BytesIO(raw)):
                api.uname.return_value.release = m.KERNEL
                api.fsdecode.side_effect = os.fsdecode
                api.getpid.return_value = 51
                api.O_PATH = 0
                api.O_DIRECTORY, api.O_NOFOLLOW = os.O_DIRECTORY, os.O_NOFOLLOW
                api.open.side_effect = [7, 8, 9, 10]
                api.close.side_effect = lambda fd: None
                if raw == rows:
                    self.assertEqual(m.capture(p), expected)
                else:
                    with self.assertRaises(c.Blocked):
                        m.capture(p)
                self.assertEqual([x.args[0] for x in api.close.call_args_list], [10, 9, 8, 7])

    def test_parent_checks_before_return(self):
        from . import mapping as m
        for case in m.CASES:
            for stable in (False, True):
                for drift in (False, True):
                    p, r = self.example(case)
                    actor = fixtures.Fixture()
                    actor.filter_ticket, actor.mapping_ticket = None, p
                    actor.end = fixtures.time.monotonic() + 5
                    actor.case = "C1.valid" if stable else case
                    samples = r.pop("mount_evidence")
                    if drift:
                        samples[1]["rows"].pop("/")
                    parent = Mock()
                    parent.recv.return_value = json.dumps(r.pop("observations")).encode()
                    r.pop("observer_pid")
                    with patch.object(m, "capture", side_effect=samples), patch.object(fixtures, "os") as api, \
                            patch.object(fixtures, "channel", return_value=contextlib.nullcontext((parent, Mock()))):
                        api.fork.return_value = 52
                        api.waitpid.return_value = (52, 0)
                        api.waitstatus_to_exitcode.return_value = 0
                        if drift:
                            with self.assertRaises(c.Failed):
                                actor.observe(dict(p, case=actor.case), 0, r)
                        else:
                            actor.observe(dict(p, case=actor.case), 0, r)
                            self.assertEqual(r["observer_pid"], 52)
                        self.assertEqual(r["mount_evidence"], samples)

    def test_restricted_thread_binding(self):
        from . import mapping as m
        p, r = self.example()
        expected = r["observations"]["thread_samples"][0]
        status = ("Pid: 52\nTgid: 52\nPPid: 51\nThreads: 1\nTracerPid: 0\nNoNewPrivs: 1\nGroups:\n"
                  "Uid: 59001 59001 59001 59001\nGid: 59001 59001 59001 59001\n"
                  "CapInh: 0\nCapPrm: 0\nCapEff: 0\nCapBnd: 0\nCapAmb: 0\n")
        with patch.object(m, "os") as api, patch.object(m, "namespace", return_value=expected["namespace"]), \
                patch.object(m.threading, "get_native_id", return_value=52), \
                patch.object(Path, "samefile", return_value=True), patch.object(Path, "read_text") as read, \
                patch.object(Path, "read_bytes", return_value=b"0 0 4294967295\n") as maps:
            api.getpid.return_value, api.getppid.return_value = 52, 51
            read.return_value = status
            self.assertEqual(m.thread_sample(p), expected)
            for term in ("Threads: 1", "NoNewPrivs: 1", "TracerPid: 0", "CapEff: 0", "Groups:", "Uid: 59001"):
                read.return_value = status.replace(term, term+"2")
                with self.assertRaises(c.Blocked):
                    m.thread_sample(p)
            read.return_value = status
            maps.return_value = b"0 1 65536\n"
            with self.assertRaises(c.Blocked):
                m.thread_sample(p)


class Translated(unittest.TestCase):
    """Synthetic paired views. No namespace, fixture or application operations."""

    def setUp(self):
        from . import translated as t
        self.t = t
        self.p = p = ticket("D2.translated")
        p.update(uid=45000, gid=45001)
        self.leaf = leaf = t.ROOT/p["run"]/"parent"/"leaf"
        self.run = "a"*32
        self.end = t.now() + 45*t.SEC
        self.supervisor = [7, 8, 6]
        self.pins = pins = dict(boot=p["boot"], run=self.run, user=1, child=2, mnt=6, pid=4,
                                subject=[5, 6, 6], supervisor=self.supervisor.copy(), overflow=65534)
        rows, objects, walk = {}, {}, []
        for i, path in enumerate((*reversed(leaf.parents), leaf, t.PROC, t.A, t.B)):
            point = t.mountpoint(str(path), leaf)
            mid, dev = {str(t.A): (2, p["a"]["device"]), str(t.B): (3, p["b"]["device"]),
                        str(leaf): (4, p["a"]["device"]), "/proc": (5, "0:7")}.get(point, (1, "9:1"))
            fs = "proc" if mid == 5 else "ext4"
            rows[point] = f"{mid} 1 {dev} / {point} rw,nodev,noexec,nosuid - {fs} disk rw"
            major, minor = map(int, dev.split(":"))
            ino = i+10 if mid == 1 else 2
            owner = path in (t.A, leaf)
            mode = 0o40700 if owner else 0o40755
            mount = [mid+100, mid, 14, t.PROC_FS if mid == 5 else t.ROOT_FS, major, minor, 3]
            objects[str(path)] = [dev, ino, mode, *(t.OUTER if owner else (0, 0)), mount]
            if i < len(leaf.parts):
                walk.append([mode, *(t.INNER if owner else (0, 65534)), os.makedev(major, minor), ino, mid])
        pins["control"] = dict(objects=objects, rows=rows)
        pair = dict(direct=1)
        for key, (u, g) in (("child", t.INNER), ("outer", t.OUTER)):
            task = dict(uid_ids=[u]*4, gid_ids=[g]*4, uid_map=t.UIDMAP, gid_map=t.GIDMAP,
                        process=[5, 6], tid=5, parent_pid=7, user_namespace=2, mount_namespace=6,
                        pid_namespace=4, tracer_pid=0, no_new_privs=True, groups=[], capabilities=[0]*5)
            view = pair[key] = dict(self.clone(pins["control"]), boot=p["boot"], task=task)
            if key == "child":
                for item in view["objects"].values():
                    item[3:5] = [u, g] if item[3] else [0, 65534]
        self.pair = pair
        ns = dict(user=2, mnt=6, pid=4)
        sample = dict(tid=5, pid=5, parent=7, namespace=ns, uid=[1000]*4, gid=[1001]*4)
        self.facts = dict(tid=5, namespace=ns, maps=dict(uid=t.UIDMAP.split(), gid=t.GIDMAP.split()),
                          walks=self.clone([walk, walk]), thread_samples=[sample, sample],
                          conversions=[[i, len(walk)-1, walk[-1], walk[-1]] for i in (1, 2)],
                          cycles=1, iteration=1, before=[[1], [2]], after=[[1], [2]], state="coherent",
                          checks=["ok"]*18, capacity=[[1]*7], uuid=[[0, 17, 16, p["a"]["uuid"]]]*2,
                          access=[[1, 0, 0]]*15, indices=list(range(15)), terminal="present",
                          descriptors_threads=[18, 1], endian="little", exhaustion=[], floors=[1, 1],
                          kernel=t.KERNEL, libc=["glibc", "2.41"], maximum_seconds=0.1, peak=17,
                          python="3.13", readiness="unknown", retry="automatic", rss=[1000],
                          sample_errors=[], widths=[8, 8, 4])

    @staticmethod
    def clone(value):
        return json.loads(json.dumps(value))

    def report(self, action=lambda: None, partial=None):
        t = self.t
        msg = t.completion(action, self.facts if partial is None else partial)
        return dict(pins=self.pins, before=self.pair, after=self.clone(self.pair),
                    start=self.end-45*t.SEC, ready=self.end-44*t.SEC,
                    bootstrap_end=self.end-40*t.SEC, end=self.end, observation=msg,
                    observer_status=t.validate_completion(msg) << 8)

    def envelope(self, data):
        t = self.t
        def action():
            t.reconcile(data, self.p, self.leaf, self.run, self.supervisor, self.end)
        msg = t.completion(action, data)
        return t.encode(t.packet(self.run, "worker", self.supervisor, msg)), t.validate_completion(msg) << 8

    def finish(self, raw, status, record):
        self.t.finish(raw, status, self.supervisor, self.p, self.leaf, self.run, self.end, record)

    def exercise(self, raw, status, cleanup=False):
        actor = Mock()
        def receive(p, end, record):
            self.finish(raw, status, record)
        (actor.cleanup if cleanup else actor.observe).side_effect = receive
        with tempfile.TemporaryDirectory() as td, patch.object(self.t, "released"):
            c.run(self.p, "a"*64, Path(td), actor)
            return json.loads((Path(td)/"private.json").read_bytes())

    def test_typed_failures_through_both_boundaries(self):
        for action, reason, code in ((lambda: c.check(False, "observe.identity"), "contradiction", "observe.identity"),
                                     (lambda: c.require(False, "observe.ids"), "prerequisite-or-limit", "observe.ids"),
                                     (lambda: 1/0, "interrupted-or-unknown", "observe.exception")):
            partial = dict(iteration=1, walks=[[1]])
            result = self.exercise(*self.envelope(self.report(action, partial)))
            self.assertEqual(result["observations"], partial)
            self.assertEqual((result["reason"], result["checkpoint"]), (reason, code))
            self.assertEqual(result["status"], "FAIL" if reason == "contradiction" else "BLOCKED")
            self.assertTrue(result["retain"])

    def test_incomplete_results_are_uncertain(self):
        raw, status = self.envelope(self.report())
        self.assertEqual(status, 0)
        for bad in (b"", raw[:-1], raw+raw, b"{}", raw.replace(b'"ok"', b'"bad"'),
                    raw.replace(b'"observer_status":0', b'"observer_status":512')):
            result = self.exercise(bad, 0)
            self.assertEqual((result["reason"], result["execution"]), ("interrupted-or-unknown", "uncertain"))
        for rc in (9, 81 << 8, 2 << 8):
            self.assertEqual(self.exercise(raw, rc)["reason"], "interrupted-or-unknown")
        for field in ("observation", "observer_status", "after"):
            report = self.report()
            del report[field]
            self.assertEqual(self.exercise(*self.envelope(report))["reason"], "interrupted-or-unknown")
        for field in ("kind", "evidence", "checkpoint"):
            report = self.report()
            del report["observation"][field]
            self.assertEqual(self.exercise(*self.envelope(report))["reason"], "interrupted-or-unknown")
        failed, exit_status = self.envelope(self.report(lambda: c.check(False, "observe.identity")))
        frame = self.t.decode(failed, self.t.REPORT_LIMIT)
        del frame["data"]["evidence"]["observation"]
        self.assertEqual(self.exercise(self.t.encode(frame), exit_status)["reason"], "interrupted-or-unknown")
        self.facts.pop("state")
        self.assertEqual(self.exercise(*self.envelope(self.report()))["reason"], "interrupted-or-unknown")

    def test_uncertain_control(self):
        result = self.exercise(b"", 0, cleanup=True)
        self.assertEqual((result["status"], result["cleanup"], result["retain"]), ("BLOCKED", "uncertain", True))

    def test_both_wrong_walks(self):
        for i in range(len(self.leaf.parts)):
            for column in range(6):
                bad = self.clone(self.facts)
                for walk in bad["walks"]:
                    walk[i][column] += 1
                with self.assertRaises(c.Failed):
                    self.t.compare_provider(bad, self.pins, self.leaf, self.pair["child"])
        for walk in self.facts["walks"]:
            walk[-2][4] += 1
        result = self.exercise(*self.envelope(self.report()))
        self.assertEqual(result["checkpoint"], "translated.provider-descriptors")
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["observations"], self.facts)

    def test_order_coverage_and_conversion(self):
        for which in range(2):
            for change in ("order", "missing", "conversion"):
                bad = self.clone(self.facts)
                walk = bad["walks"][which]
                if change == "order":
                    walk[0], walk[1] = walk[1], walk[0]
                elif change == "missing":
                    walk.pop(1)
                else:
                    bad["conversions"][which][3][5] += 1
                with self.assertRaises(ValueError if change == "missing" else c.Failed):
                    self.t.compare_provider(bad, self.pins, self.leaf, self.pair["child"])

    def test_supervisor_and_window_pins(self):
        raw, status = self.envelope(self.report())
        self.supervisor[1] += 1
        self.assertEqual(self.exercise(raw, status)["reason"], "interrupted-or-unknown")
        self.assertEqual(self.exercise(*self.envelope(self.report()))["reason"], "interrupted-or-unknown")
        self.supervisor[1] -= 1
        report = self.report()
        report["after"]["child"]["task"]["process"][1] += 1
        self.assertEqual(self.exercise(*self.envelope(report))["reason"], "interrupted-or-unknown")

    def test_credential_and_mount_gates(self):
        for side in ("child", "outer"):
            for field in ("uid_ids", "gid_ids", "groups", "capabilities", "no_new_privs",
                          "user_namespace", "pid_namespace", "mount_namespace", "parent_pid", "tid"):
                pair = self.clone(self.pair)
                pair[side]["task"][field] = None
                with self.assertRaises((ValueError, TypeError)):
                    self.t.check_pair(pair, self.pins, self.leaf)
        for name in self.pair["child"]["objects"]:
            pair = self.clone(self.pair)
            pair["child"]["objects"][name][5][2] |= self.t.IDMAP
            with self.assertRaises(ValueError):
                self.t.check_pair(pair, self.pins, self.leaf)

    def test_separate_role_receipt(self):
        t = self.t
        pins = dict(collector="a"*64, compressor="b"*64, rehearsal="c"*64)
        for role in ("collector", "compressor"):
            proof = dict(prior_record=pins[role], translation=dict(
                uid=t.UIDMAP, gid=t.GIDMAP, inner=list(t.INNER), rehearsal=pins["rehearsal"]))
            t.check_provenance(dict(role=role), proof, dict(d2=pins))
            with self.assertRaises(c.Blocked):
                t.check_provenance(dict(role=role), proof, {})
            with self.assertRaises(c.Blocked):
                t.check_provenance(dict(role=role), proof, dict(d2=dict(pins, **{role:"d"*64})))

    def test_complete_record(self):
        raw, status = self.envelope(self.report())
        self.assertEqual(self.exercise(raw, status)["status"], "PASS")
        with patch.object(self.t, "released") as release:
            record = dict(control={})
            self.finish(raw, status, record)
            self.finish(raw, status, record["control"])
            self.assertEqual(release.call_count, 2)
        self.assertLess(len(json.dumps(record)), 65536)

    def test_acquisition_retains_partial_evidence(self):
        t = self.t
        ref = dict(source="a", valid=True, leaf=(9, 2, 0o40700, *t.OUTER))
        def observe(inner, path, barrier, deadline, reference, evidence):
            self.assertIsNone(barrier)
            self.assertEqual(reference["leaf"][3:], t.INNER)
            self.assertEqual((inner["uid"], inner["gid"]), t.INNER)
            evidence["iteration"] = 1
            c.check(False, "observe.access")
        facts = {}
        with patch.object(t, "CONTEXT", (self.p, ref)), patch.object(t, "observe", observe), \
             patch("native_acceptance.mapping.thread_sample", return_value={}), \
             patch.object(Path, "read_bytes", side_effect=[t.UIDMAP.encode(), t.GIDMAP.encode()]):
            msg = t.completion(lambda: t.acquire(self.leaf, self.end, facts), facts)
        self.assertEqual(ref["leaf"][3:], t.OUTER)
        self.assertEqual(msg, dict(kind="failed", checkpoint="observe.access", evidence=dict(iteration=1)))

    def test_limits_and_canonical_frames(self):
        t = self.t
        for limit in (t.LIMIT, t.REPORT_LIMIT):
            frame = t.encode(dict(x="a"*(limit-8)))
            self.assertEqual(len(frame), limit)
            t.decode(frame, limit)
            for raw in (frame+b" ", b'{"a":1,"a":2}', b'{"x": 1}', b'{"x":NaN}'):
                with self.assertRaises(ValueError):
                    t.decode(raw, limit)
        raw, status = self.envelope(self.report())
        self.assertLess(len(raw), t.REPORT_LIMIT)
        for value in (self.report()["observation"], self.pair["child"]):
            packet = t.packet(self.run, "walks", self.pins["subject"], value)
            self.assertLess(len(t.encode(packet)), t.LIMIT)
        self.assertEqual(self.exercise(raw, status, cleanup=True)["status"], "PASS")


class TransitionReview(unittest.TestCase):
    """Synthetic parent snapshots and scripted child messages. No mount or fork."""

    def setUp(self):
        self.t = fixtures.transitions

    def fixture(self, case):
        t = self.t
        f, p = fixtures.Fixture(), ticket(case)
        f.case, f.run_id = case, p["run"]
        f.uid, f.gid = p["uid"], p["gid"]
        f.base = c.ROOT / f.run_id
        f.parent, f.other = f.base/"parent", f.base/"other"
        f.path = f.parent/"leaf"
        root = Path("/")
        rows, before = {}, {}

        def attach(path, mid, parent, key):
            disk = p[key]
            opts = "rw" if key == "system" else "rw,nosuid,nodev,noexec"
            node = disk["node"] + ("3" if key == "system" else "1")
            rows[mid] = f'{mid} {parent} {disk["device"]} / {path} {opts} - ext4 /dev/{node} rw'
            minor = int(disk["device"][-1])
            mount = [100+mid, mid, 0 if key == "system" else 14, 0xef53, 9, minor, 3]
            return [disk["device"], 2, 0o40755, 0, 0, mount]

        def identity(obj):
            return tuple(t.projection(obj)[3:5] + obj[2:5])

        before[root] = attach(root, 1, 0, "system")
        for i, k in enumerate([*f.path.parents, f.other, f.path], 10):
            if k != root:
                before[k] = ["9:1", i, 0o40755, 0, 0, before[root][5]]
        for k, mid, disk in ((t.A, 2, "a"), (t.B, 3, "b")):
            before[k] = attach(k, mid, 1, disk)
        f.before = {k:identity(before[k]) for k in (t.A, t.B, c.ROOT)}
        f.layout = ("\n".join(rows.values())+"\n").encode()
        f.created = [(k, identity(before[k])[:2]) for k in (f.base, f.other, f.parent, f.path)]
        f.fallback = identity(before[f.path])
        if case == "G4.prefix":
            before[f.parent][2] = 0o40775
        prepared = [0o40700, f.uid, f.gid]
        if case in t.MOUNTS:
            before[t.A][2:5] = prepared
            leaf = before[f.path] = attach(f.path, 8, 1, "a")
            leaf[2:5] = prepared
            row = t.row_for(rows, f.path, leaf, 1, p["a"])
            lower = t.layer(row, leaf)
            covered = (t.row_for(rows, root, before[root], None, p["system"]), *f.fallback[:2])
            f.stack = [(f.path, lower, covered)]
            f.layers = [dict(covered=covered, mounted=lower)]
        else:
            before[f.path][2:5] = prepared
            f.objects = dict(original=f.fallback, prepared=identity(before[f.path]))
        initial = rows.copy()
        after = before.copy()
        if case in t.COVER:
            after[f.path] = attach(f.path, 5, 8, "b")
        elif case in t.RESTRICT:
            rows[8] = rows[8].replace(" rw,", " ro,")
            after[f.path] = leaf[:5] + [[108, 8, 15, 0xef53, 9, 2, 3]]
        else:
            after[f.path] = ["9:1", 99, *before[f.path][2:]]
        f.mount_pins = t.pins(before)
        f.fallback_pins = {**f.mount_pins, str(f.path):before[root][5][0]}
        return f, p, initial, rows, before, after

    def test_reject_foreign_or_misassociated_layers(self):
        t = self.t
        for case in t.MOUNTS:
            for fault in ("cover", "inode", "parent", "source", "lower", "flags", "unique"):
                f, p, old, _, before, _ = self.fixture(case)
                if fault == "cover":
                    old[7] = old[8].replace("8 1 ", "7 8 ")
                elif fault == "inode":
                    before[f.path][1] += 1
                elif fault == "parent":
                    old[8] = old[8].replace("8 1 ", "8 2 ")
                elif fault == "source":
                    old[8] = old[8].replace("vdb1", "vdc1")
                elif fault == "lower":
                    f.layers[0]["covered"] = None
                elif fault == "flags":
                    old[8] = old[8].replace("noexec", "exec")
                else:
                    before[f.path][5][0] = before[t.A][5][0]
                with self.subTest(case=case, fault=fault), self.assertRaises(c.Blocked):
                    t.validate_initial(f, p, old, before)

    def test_no_unguarded_operation(self):
        for case in self.t.MOUNTS:
            f, *_ = self.fixture(case)
            with patch.object(fixtures, "identity", side_effect=f.before.__getitem__), \
                    patch.object(self.t, "syscall") as syscall, patch.object(fixtures, "tool") as tool:
                with self.assertRaises(c.Blocked):
                    f.transition()
                syscall.assert_not_called()
                tool.assert_not_called()

    def test_late_substitution_closes_detached_copy(self):
        for case in self.t.MOUNTS:
            with patch.object(self.t, "detached_id", return_value=901), \
                    patch.object(self.t, "syscall", return_value=90) as call, patch.object(os, "close") as close:
                with self.assertRaises(c.Blocked):
                    self.t.mutate(case, 43, 46, Mock(side_effect=c.Blocked()))
                if case in self.t.COVER:
                    call.assert_called_once_with(428, 43, b"", 0x1001 | os.O_CLOEXEC)
                    close.assert_called_once_with(90)
                else:
                    call.assert_not_called()

    def test_incomplete_or_wrong_transition(self):
        for case in self.t.CASES:
            f, p, old, new, before, after = self.fixture(case)
            for table, view in ((old, before), ({**new, 70:"foreign"}, after)):
                with self.assertRaises(c.Blocked):
                    self.t.validate_delta(case, f.path, p, old, table, before, view)
            if case in self.t.RESTRICT:
                new[8] = new[8][:-2] + "ro"
                with self.assertRaises(c.Blocked):
                    self.t.validate_delta(case, f.path, p, old, new, before, after)

    def test_restoration_rechecks_exposed_layer(self):
        t = self.t
        for case in t.COVER:
            f, p, old, new, before, after = self.fixture(case)
            f.transition_layout = new, after, old, before
            f.end = 1
            lower = f.stack[0][1]
            upper = t.layer(t.row_for(new, f.path, after[f.path], 8, p["b"]), after[f.path])
            with patch.object(fixtures, "visible", side_effect=[upper, upper, lower]), \
                    patch.object(Path, "resolve", return_value=f.path), \
                    patch.object(t, "reopen", side_effect=[(new, after), (new, after)]), \
                    patch.object(fixtures, "tool") as tool:
                f.own_mount(f.path, lower)
                with self.assertRaises(c.Failed):
                    f.unmount_owned()
                self.assertEqual(tool.call_count, 1)
                self.assertEqual(len(f.stack), 1)

    def complete(self, result, p, task, paths):
        case = p["case"]
        prefix = case == "G4.prefix"
        checks = ["evidence_inconsistent: unknown, retry=automatic"]
        if prefix:
            checks.insert(0, "ancestor_writable: blocked, retry=operator")
            result["ancestors"] = [dict(path=str(k), object=w, status="present", access=None)
                                   for k, w in zip(paths, result["walks"][0], strict=True)]
        if case != "G3.disputed":
            result["capacity"] = [] if prefix else [[4096, 100, 80, 70, 60, 50, 40]]
        source = "system" if case == "F2.object" else "a"
        uuid = [0, 17, 16, p[source]["uuid"]]
        result.update(assessment=dict(findings=len(checks), samples=int(not prefix), withheld=True),
                      checks=checks, state="disputed", readiness="blocked" if prefix else "unknown",
                      retry="operator" if prefix else "automatic", cycles=1, iteration=1, rss=[128],
                      maximum_seconds=0.01, descriptors_threads=[6, 1], widths=[8, 8, 4], floors=[1, 1],
                      indices=[i for i in range(len(paths)-1) for _ in range(2)],
                      access=[[1, 0, 0], [2, -1, errno.EACCES]] * (len(paths)-1),
                      uuid=[] if prefix else [uuid] if case == "F2.mount" else [uuid, uuid],
                      peak=19, exhaustion=[], sample_errors=[], endian="little",
                      kernel=self.t.kernel.KERNEL, libc=["glibc", "2"], python="3.13.5",
                      maps={k:task[k+"_map"].split() for k in ("uid", "gid")})
        if not prefix:
            result["access"].extend([[1, 0, 0], [4, 0, 0], [2, 0, 0]])
            result["indices"].extend([len(paths)-1]*3)

    def exercise(self, case, fault=None):
        import time
        t = self.t
        f, p, old, new, before, after = self.fixture(case)
        task = dict(mount_namespace=6, user_namespace=1, pid_namespace=10,
                    uid_map="0 0 4294967295", gid_map="0 0 4294967295")
        paths = [*reversed(f.path.parents), f.path]
        if case == "G4.prefix":
            paths.pop()
        targets = paths if case == "G4.prefix" else paths + [paths[-1]]
        first = list(range(10, 10+len(targets)))
        last = list(range(20, 20+len(targets)))
        pinned = after if case in t.RESTRICT else before
        walks = [[t.projection(view[k]) for k in paths] for view in (before, after)]
        conversions = [] if case == "G4.prefix" else [
            [i, len(w)-1, w[-1], w[-1]] for i, w in enumerate(walks, 1)]
        result = dict(walks=walks, tid=42, namespace=dict(mnt=6, user=1, pid=10),
                      before=t.relevant(old, f.path), after=t.relevant(new, f.path),
                      conversions=conversions)
        self.complete(result, p, task, paths)
        if callable(fault):
            fault(result)
        if fault == "matching-wrong":
            for walk in walks:
                walk[1][4] += 1
        if fault == "wrong-row":
            result["after"] = [row.copy() for row in result["after"]]
            result["after"][0][1] += 1
        if fault == "wrong-task":
            result["tid"] += 1
        state = dict(held=False, stage="")
        self.record, self.acks = dict(request="pin", layers=f.layers), []
        self.operations = []

        def frame(phase, handles):
            return t.encode(dict(phase=phase, handles=handles, key="key"))

        def incoming(*args):
            stage, raw = next(messages)
            state["stage"] = stage
            return raw, [], 0, None

        messages = iter([("ready", frame("ready", [])),
                         ("change", frame("change", [first])),
                         ("final", frame("final", [first, last])),
                         ("result", t.encode(result))])
        sock = Mock()
        sock.recvmsg.side_effect = incoming
        sock.recv.return_value = b""
        sock.send.side_effect = lambda b: self.acks.append(t.decode(b)["resume"]) or len(b)

        def held(pid, fd, readable):
            self.assertEqual(pid, 42)
            self.assertEqual(readable, case != "G4.prefix" and fd in (first[-1], last[-1]))
            if fault == "reordered" and fd == 10:
                return before[paths[1]]
            return (pinned if state["held"] else before)[targets[first.index(fd)]] if fd in first \
                else after[targets[last.index(fd)]]

        def reopen(anchors):
            if f.other/"initial" in anchors:
                return new, {f.other/"initial":before[f.path]}
            if fault == "substitution" and state["stage"] == "change":
                return new, after
            if fault == "drift" and state["stage"] == "final":
                return old, before
            return (new, after) if state["held"] else (old, before)

        def identity(path):
            obj = (after if state["held"] else before)[path]
            return tuple(t.projection(obj)[3:5] + obj[2:5])

        def change(*args):
            self.operations.append(args)
            if fault == "syscall":
                raise OSError()
            state["held"] = fault != "no-op"
            if case == "F2.object":
                f.objects["replacement"] = t.identity(after[f.path])
            return 12345 if fault == "wrong-cover" else after[f.path][5][0]

        def visible(path):
            if state["held"]:
                return t.layer(t.row_for(new, path, after[path], 8, p["b"]), after[path])
            return f.stack[0][1]

        f.directory, f.mode = Mock(), Mock()
        f.filter_ticket = f.mapping_ticket = None
        f.end = time.monotonic()+5
        owner = Mock()
        owner.change.side_effect = change
        with patch.multiple(t, subject=Mock(return_value=task), process=lambda n:[n, 7, 6],
                            select=Mock(return_value=([], [], [])),
                            mutate=change, held_fd=held, reopen=reopen,
                            sample=lambda a:(new, pinned) if state["held"] else (old, before)), \
                patch.object(os, "uname", return_value=Mock(machine="aarch64", release=t.kernel.KERNEL)), \
                patch.object(os, "waitpid", return_value=(42, 0)), \
                patch.object(os.path, "lexists", return_value=False), \
                patch.object(t.kernel, "anchor", side_effect=lambda stack, k:k), \
                patch.object(t.kernel, "obj", return_value=after[f.path]), \
                patch.multiple(fixtures, identity=identity, visible=visible), \
                patch.object(t, "Replacement", return_value=owner), \
                patch.object(os, "fork", return_value=42), patch.object(fixtures, "digest", return_value="key"), \
                patch.object(fixtures, "channel", return_value=contextlib.nullcontext((sock, Mock()))):
            f.child(p, self.record, True)
        self.assertLess(len(t.encode(self.record)), 65536)

    def test_all_five_barriers(self):
        for case in ["F2.object", *sorted(self.t.MOUNTS)]:
            with self.subTest(case=case):
                self.exercise(case)
                self.assertEqual(self.acks, ["ready", "change", "final"])
                self.assertEqual(len(self.operations), 1)
                self.assertEqual(self.record["barrier"][-1], "W1-finalized")
                self.assertEqual(self.record["transition"]["events"][-1][0], "exit")

    def test_no_ack_on_unverified_change(self):
        for case in self.t.MOUNTS:
            for fault in ("substitution", "reordered", "syscall", "no-op", "drift"):
                with self.subTest(case=case, fault=fault):
                    with self.assertRaises((c.Blocked, OSError, c.Failed)):
                        self.exercise(case, fault)
                    self.assertEqual(self.acks, ["ready", "change"] if fault == "drift" else ["ready"])
                    if fault in ("reordered", "substitution"):
                        self.assertFalse(self.operations)

    def test_setup_to_w0_identity(self):
        for case in self.t.MOUNTS:
            for k in ("leaf", self.t.A, self.t.B):
                trial = self.fixture(case)
                f, p, old, new, before, after = trial
                path = f.path if k == "leaf" else k
                before[path][5][0] += 1000
                with self.subTest(case=case, path=path), patch.object(self, "fixture", return_value=trial):
                    with self.assertRaises(c.Blocked) as error:
                        self.exercise(case)
                    self.assertEqual(error.exception.checkpoint, "transition.established-mounts")
                    self.assertFalse(self.operations)
                    self.assertFalse(self.acks)

    def test_new_and_retained_mount_ids(self):
        for case in self.t.COVER:
            with self.assertRaises(c.Blocked) as error:
                self.exercise(case, "wrong-cover")
            self.assertEqual(error.exception.checkpoint, "transition.detached-cover")
            self.assertEqual(self.acks, ["ready"])
        for case in self.t.RESTRICT:
            trial = self.fixture(case)
            f, p, old, new, before, after = trial
            after[f.path][5][0] += 1
            with patch.object(self, "fixture", return_value=trial), self.assertRaises(c.Blocked):
                self.exercise(case)
            self.assertEqual(self.acks, ["ready"])

    def test_incomplete_parent_evidence(self):
        for case in self.t.CASES:
            def strip(obs):
                for key in ("state", "checks", "readiness", "retry", "assessment"):
                    del obs[key]
            for damage in (strip, lambda o:o.pop("rss"), lambda o:o.update(peak=True),
                           lambda o:o.update(checks=[]), lambda o:o.update(after=[]),
                           lambda o:o["access"].pop(), lambda o:o["assessment"].pop("withheld")):
                with self.subTest(case=case), self.assertRaises(c.Blocked):
                    self.exercise(case, damage)
                self.assertEqual(self.record["child_exit"], 0)
                self.assertIn("walks", self.record["observations"])
                self.assertEqual(self.record["barrier"], ["W0", "change", "held"])

    def test_suppression_is_case_specific(self):
        for case in self.t.CASES:
            if case == "G3.disputed":
                damage = lambda o:o.update(capacity=[])
            elif case == "G4.prefix":
                damage = lambda o:o.pop("ancestors")
            else:
                damage = lambda o:o.update(capacity=[])
            with self.assertRaises(c.Blocked):
                self.exercise(case, damage)
            self.assertNotIn("W1-finalized", self.record["barrier"])
            if case == "G3.disputed":
                self.assertNotIn("capacity", self.record["observations"])
            with self.assertRaises(c.Failed):
                self.exercise(case, lambda o:o["assessment"].update(withheld=False))
            self.assertNotIn("W1-finalized", self.record["barrier"])
        with self.assertRaises(c.Failed):
            self.exercise("G4.prefix", lambda o:o["ancestors"][0].update(access="allowed"))
        self.assertNotIn("W1-finalized", self.record["barrier"])

    def test_assessment_contradictions(self):
        for case in self.t.CASES:
            for damage in (lambda o:o.update(state="coherent"), lambda o:o.update(readiness="ready"),
                           lambda o:o.update(retry="none")):
                with self.assertRaises(c.Failed):
                    self.exercise(case, damage)
                self.assertNotIn("W1-finalized", self.record["barrier"])

    def test_real_assessment_shapes(self):
        for case in self.t.CASES:
            p, record = Retention().acquisition(case)
            obs = record["observations"]
            task = dict(uid_map="0 0 4294967295", gid_map="0 0 4294967295",
                        mount_namespace=1, user_namespace=2, pid_namespace=1)
            self.t.reconcile(obs, obs["walks"], [obs["before"], obs["after"]], task, 71, p)
            self.assertEqual("capacity" in obs, case != "G3.disputed")

    def test_independent_comparison(self):
        for case in self.t.CASES:
            for fault in ("matching-wrong", "wrong-row", "wrong-task"):
                with self.assertRaises(c.Failed):
                    self.exercise(case, fault)

    def test_failed_and_incomplete_results(self):
        import time
        t = self.t
        for exit_code in (0, 2, 3):
            sock, record = Mock(), {}
            raw = b'{"checkpoint":"partial","walks":[[]]}'
            sock.recvmsg.return_value = raw, [], 0, None
            sock.recv.return_value = b""
            with patch.object(t, "prove", side_effect=t.EarlyResult(raw)), \
                    patch.object(os, "waitpid", return_value=(42, exit_code << 8)):
                args = (None, ticket("F2.object"), sock, "key", time.monotonic_ns()+10**9, record, 42)
                if exit_code:
                    self.assertEqual(t.supervise(*args), (raw, exit_code << 8))
                else:
                    with self.assertRaises(c.Blocked):
                        t.supervise(*args)
                self.assertEqual(record["observations"]["checkpoint"], "partial")

    def test_wrong_sequence_loss_and_timeout(self):
        import time
        t = self.t
        sock = Mock()
        for key, phase, raw, end in (
                ("other", "ready", None, 10**9), ("key", "change", None, 10**9),
                ("key", "ready", b"", 10**9), ("key", "ready", None, -1)):
            payload = raw if raw is not None else t.encode(dict(key=key, phase=phase, handles=[]))
            sock.recvmsg.return_value = payload, [], 0, None
            with self.assertRaises(c.Blocked):
                t.expect_event(sock, "key", "ready", time.monotonic_ns()+end)

    def test_real_trace_hook_order(self):
        t = self.t
        pause = Mock()
        trace = t.WindowTrace(Path("/leaf"), pause)
        snapshots = []
        pause.exchange.side_effect = lambda phase, handles: snapshots.append(
            (phase, [list(g) for g in handles]))
        ops = observe.linux_storage._Linux
        with patch.object(ops, "open_path", side_effect=[10, 11, 20, 21]), \
                patch.object(ops, "open_readable", side_effect=[12, 22]), \
                patch.object(ops, "credentials", return_value=None), \
                patch.object(observe, "descriptor", return_value=[0o40700, 1, 2, 3, 4, 5]), \
                patch.object(os, "O_PATH", 0x200000, create=True), \
                patch("fcntl.fcntl", return_value=os.O_RDONLY):
            trace.credentials(None)
            for _ in range(2):
                root = trace.open_path("/", None)
                trace.open_readable(trace.open_path("leaf", root))
                trace.credentials(None)
        self.assertEqual(snapshots, [("change", [[10, 11, 12]]),
                                    ("final", [[10, 11, 12], [20, 21, 22]])])

    def test_subject_binding(self):
        t, p = self.t, ticket("F2.object")
        parent, child = [41, 101, 6], [42, 104, 6]
        task = dict(parent_pid=41, mount_namespace=6, pid_namespace=77,
                    user_namespace=1, uid_ids=[p["uid"]]*4, gid_ids=[p["gid"]]*4,
                    uid_map="uid_map", gid_map="gid_map")
        with patch.object(t, "process", return_value=parent), \
                patch.object(os, "stat", return_value=Mock(st_ino=77)), \
                patch.object(Path, "read_text", return_value=p["boot"]), \
                patch.object(t.kernel, "capture_subject", return_value=task) as capture:
            self.assertEqual(t.subject(p, parent, child), task)
            capture.assert_called_with((42, 104), t.process, self_view=False)
            for field in ("parent_pid", "mount_namespace", "pid_namespace", "user_namespace",
                          "uid_ids", "gid_ids", "uid_map", "gid_map"):
                capture.return_value = {**task, field:"wrong"}
                with self.assertRaises(c.Blocked):
                    t.subject(p, parent, child)
            capture.return_value = task
            t.process.return_value = [41, 111, 6]
            with self.assertRaises(c.Blocked):
                t.subject(p, parent, child)

    def test_fdinfo_and_kernel_agreement(self):
        t = self.t
        obj = ["9:1", 100, 0o40755, 0, 0, [78, 10, 0, 0xef53, 9, 1, 3]]
        with patch.object(t.kernel, "bounded_text") as info, patch.object(os, "open", return_value=45), \
                patch.object(os, "O_PATH", 0x200000, create=True), patch.object(os, "close") as close, \
                patch.object(t.kernel, "obj", return_value=obj):
            info.return_value = "flags: 010000000\nmnt_id: 10\nino: 100\n"
            self.assertEqual(t.held_fd(42, 17, False), obj)
            with self.assertRaises(c.Blocked):
                t.held_fd(42, 17, True)
            info.return_value = "flags: 00\nmnt_id: 11\nino: 100\n"
            with self.assertRaises(c.Blocked):
                t.held_fd(42, 17, True)
            self.assertEqual(close.call_count, 2)

    def test_setup_pins_before_metadata_and_attachment(self):
        import time
        t = self.t
        for case in t.MOUNTS:
            for fault in (None, "foreign", "late"):
                f, p, old, _, before, _ = self.fixture(case)
                f.end = time.monotonic()+10
                lower = f.stack.pop()[1]
                f.layers.clear()
                base = {k:v for k,v in old.items() if k != 8}
                leaf = ["9:1", f.fallback[1], 0o40755, 0, 0, before[Path("/")][5]]
                prepared = {**before, f.path:leaf}
                if case == "G4.prefix":
                    before[f.parent][2] = 0o40755
                initial = {**prepared, t.A:["9:2", 2, 0o40755, 0, 0, before[t.A][5]]}
                f.before[t.A] = t.identity(initial[t.A])
                def sample(anchors):
                    return (base, prepared) if chown.called else (base, initial)

                def reopen(anchors):
                    if fault == "foreign" or attach.called and fault == "late":
                        return old, before
                    return (old, before) if attach.called and attach.valid else sample(anchors)

                def move(source, target, verify):
                    self.assertEqual((source, target), (t.A, f.path))
                    verify()
                    attach.valid = True
                    return before[f.path][5][0]

                with patch.object(t.kernel, "anchor", side_effect=lambda stack, k:k), \
                        patch.object(t.kernel, "obj", side_effect=lambda fd:sample(None)[1][t.A]), \
                        patch.object(os, "open", return_value=92), patch.object(os, "close"), \
                        patch.object(os, "fchown", create=True) as chown, patch.object(os, "fchmod"), \
                        patch.multiple(t, sample=sample, reopen=reopen), \
                        patch.object(fixtures, "visible", return_value=lower), \
                        patch.object(t, "attach", side_effect=move) as attach:
                    attach.valid = False
                    if fault:
                        with self.assertRaises(c.Blocked):
                            t.prepare_mount(f, p)
                        self.assertFalse(attach.valid)
                        self.assertEqual(chown.called, fault == "late")
                    else:
                        t.prepare_mount(f, p)
                        self.assertTrue(attach.valid)
                        self.assertEqual(f.stack[-1][1], lower)

    def test_unexpected_input_and_eof(self):
        import socket
        for pending in (True, False):
            left, right = socket.socketpair()
            with left, right:
                self.t.quiet(left)
                if pending:
                    right.sendall(b"duplicate")
                else:
                    right.close()
                with self.assertRaises(c.Blocked):
                    self.t.quiet(left)
