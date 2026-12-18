"""Deployment checks use only synthetic configuration and policy documents."""

import io
import itertools
import json
import tempfile
import unittest
from contextlib import ExitStack
from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest.mock import patch

from uci_monitor import deployment
from uci_monitor.config import ConfigurationError, load_config
from uci_monitor.deployment import (
    Check, Readiness, Reason, Report, Retry, Role, check_configuration, load_policy,
)


ARCHIVE = "/example/monitor/telemetry"
UUID = "12345678-1234-4234-8234-123456789abc"
POLICY = f"""
[storage]
archive_directory = "{ARCHIVE}"
mountpoint = "{ARCHIVE}"
filesystem_type = "ext4"
filesystem_uuid = "{UUID}"
minimum_available_bytes = 536870912
minimum_available_inodes = 1024
"""
SITE = {
    "capture.gateway": "PRIVATE.example.invalid",
    "capture.interface": "fake0",
    "capture.port": 8080,
    "capture.mac": "02:00:00:00:00:01",
    "capture.user": "fixture",
    "authentication.key_file": "/example/PRIVATE/key",
    "archive.directory": ARCHIVE,
}


def application(fields):
    return "".join(f"{key} = {json.dumps(value)}\n" for key, value in fields.items())


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.policy = self.root / "deployment.toml"
        self.config = self.root / "application.toml"
        self.policy.write_text(POLICY)
        self.config.write_text(application(SITE))

    def check(self, role=Role.COLLECTOR):
        return check_configuration(role, self.config, self.policy)

    def blocked(self, report, reason):
        self.assertEqual(report.readiness, Readiness.BLOCKED)
        self.assertEqual(report.retry, Retry.OPERATOR)
        self.assertIn(reason, [c.reason for c in report.checks])
        self.assertNotIn("PRIVATE", repr(report))
        self.assertNotIn(str(self.root), repr(report))

    def reject_policy(self, *texts):
        for text in texts:
            with self.subTest(text=text):
                self.policy.write_text(text)
                with self.assertRaises(ConfigurationError) as caught:
                    load_policy(self.policy)
                self.assertNotIn("PRIVATE", str(caught.exception))
                self.assertNotIn(str(self.root), str(caught.exception))
                self.blocked(self.check(), Reason.POLICY_INVALID)

    def test_example_policy_and_immutability(self):
        example = Path(__file__).absolute().parents[1] / "deployment/deployment.example.toml"
        policy = load_policy(example)
        self.assertEqual(policy.archive_directory, Path(ARCHIVE))
        self.assertEqual(policy, load_policy(self.policy))
        self.assertNotIn(ARCHIVE, repr(policy))
        with self.assertRaises(FrozenInstanceError):
            policy.archive_directory = Path("/other")

    def test_missing_or_extra_policy_fields(self):
        self.reject_policy("", "[storage]", "archive_directory='/a'", "[PRIVATE]",
                           POLICY + "PRIVATE='PRIVATE'", POLICY + "[clock]",
                           POLICY + "[storage.extra]", POLICY + "dedicated_mount=true")

    def test_all_storage_fields_required_and_strict(self):
        for line in POLICY.splitlines():
            if "=" in line:
                key = line.split()[0]
                self.reject_policy(POLICY.replace(line, ""), POLICY.replace(line, f"{key}=true"))

    def test_capacity_thresholds_are_positive_integers(self):
        for original in ("536870912", "1024"):
            self.reject_policy(*(POLICY.replace(original, v)
                                 for v in ("0", "-1", "true", "1.0", '"PRIVATE"', "[]")))

    def test_capacity_thresholds_explicit_for_both_roles(self):
        self.policy.write_text(POLICY.replace("536870912", "1").replace("1024", "7"))
        policy = load_policy(self.policy)
        self.assertEqual((policy.minimum_available_bytes, policy.minimum_available_inodes), (1, 7))
        for line in POLICY.splitlines():
            if line.startswith("minimum_"):
                self.policy.write_text(POLICY.replace(line, ""))
                for role in Role:
                    self.blocked(self.check(role), Reason.POLICY_INVALID)

    def test_storage_mountpoint_constraints(self):
        for path in ("relative", "//", "/example", ARCHIVE + "/", ARCHIVE + "/.",
                     ARCHIVE + "/..", "/example//monitor/telemetry"):
            self.reject_policy(POLICY.replace(f'mountpoint = "{ARCHIVE}"',
                                              f'mountpoint = "{path}"'))

    def test_root_and_uuid_case(self):
        self.policy.write_text(POLICY.replace(f'mountpoint = "{ARCHIVE}"', 'mountpoint = "/"')
                               .replace(UUID, UUID.upper()))
        policy = load_policy(self.policy)
        self.assertEqual(policy.mountpoint, Path("/"))
        self.assertEqual(policy.filesystem_uuid, UUID)

    def test_unsupported_storage_identifiers(self):
        for value in ("PRIVATE", "", UUID.replace("-", ""), "{" + UUID + "}",
                      "0" * 8 + "-0000-0000-0000-" + "0" * 12, UUID + " "):
            self.reject_policy(POLICY.replace(UUID, value))
        self.reject_policy(POLICY.replace("ext4", "xfs"), POLICY.replace("ext4", ""))

    def test_wrong_table_and_scalar_types(self):
        self.reject_policy("storage=1", "[[storage]]\narchive_directory='/a'",
                           *("storage.archive_directory=" + x for x in
                             ("true", "7", "1.2", "nan", "2026-12-17", "[]", "{}")))

    def test_malformed_duplicate_and_invalid_encoding(self):
        self.reject_policy("[PRIVATE", POLICY + POLICY, POLICY + 'archive_directory="/other"')
        self.policy.write_bytes(b"\xffPRIVATE")
        self.blocked(self.check(), Reason.POLICY_INVALID)

    def test_unreadable_and_missing_documents(self):
        with patch.object(Path, "open", side_effect=PermissionError("PRIVATE")):
            self.blocked(self.check(), Reason.POLICY_INVALID)
        self.policy.unlink()
        self.config.unlink()
        result = self.check()
        self.blocked(result, Reason.CONFIG_INVALID)
        self.blocked(result, Reason.POLICY_INVALID)

    def test_ambiguous_policy_paths(self):
        self.reject_policy(*(POLICY.replace(f'"{ARCHIVE}"', json.dumps(path), 1) for path in (
            "", "/", "relative", "~/archive", "//host/share", "/a//b", "/a/./b",
            "/a/../b", "/a/", "/a\x00b", "/a\nb",
        )))

    def test_selection_must_be_absolute(self):
        with patch.object(Path, "open", side_effect=AssertionError):
            report = check_configuration(Role.COLLECTOR, "relative", "/a/../b")
        self.blocked(report, Reason.POLICY_INVALID)
        self.blocked(report, Reason.CONFIG_INVALID)

    def test_invalid_role_never_reads_documents(self):
        with patch.object(Path, "open", side_effect=AssertionError):
            with self.assertRaises(ValueError) as error:
                self.check("PRIVATE")
        self.assertNotIn("PRIVATE", str(error.exception))

    def test_explicit_fields_including_default_port(self):
        for role in Role:
            result = self.check(role)
            self.assertEqual(result.readiness, Readiness.READY)
            self.assertEqual(result.retry, Retry.NONE)
            self.assertEqual({c.reason for c in result.checks},
                             {Reason.POLICY_VALID, Reason.CONFIG_VALID})

    def test_every_site_field_required_for_collector(self):
        for key, reason in (
            ("capture.gateway", Reason.GATEWAY_REQUIRED),
            ("capture.interface", Reason.INTERFACE_REQUIRED),
            ("capture.mac", Reason.MAC_REQUIRED),
            ("capture.port", Reason.PORT_REQUIRED),
            ("capture.user", Reason.USER_REQUIRED),
            ("authentication.key_file", Reason.KEY_REQUIRED),
        ):
            with self.subTest(key=key):
                fields = SITE.copy()
                del fields[key]
                self.config.write_text(application(fields))
                self.blocked(self.check(), reason)
                self.assertEqual(self.check(Role.COMPRESSOR).readiness, Readiness.READY)

    def test_missing_archive_rejected_for_both(self):
        self.config.write_text("")
        for role in Role:
            self.blocked(self.check(role), Reason.ARCHIVE_REQUIRED)

    def test_relative_archive_rejected_even_if_rebased_to_expected_location(self):
        self.policy.write_text(POLICY.replace(ARCHIVE, str(self.root / "archive")))
        self.config.write_text(application({**SITE, "archive.directory": "archive"}))
        self.assertEqual(load_config(self.config)["archive_dir"], self.root / "archive")
        for role in Role:
            self.blocked(self.check(role), Reason.ARCHIVE_PATH_INVALID)

    def test_ambiguous_application_paths_before_pathlib_normalization(self):
        for key, reason in (("authentication.key_file", Reason.KEY_PATH_INVALID),
                            ("archive.directory", Reason.ARCHIVE_PATH_INVALID)):
            for path in ("relative", "/a/../b", "/example/./monitor/telemetry",
                         "/example//monitor/telemetry", "//host/a", "/", "/a/"):
                with self.subTest(key=key, path=path):
                    self.config.write_text(application({**SITE, key: path}))
                    self.blocked(self.check(), reason)

    def test_archive_mismatch_for_both(self):
        self.config.write_text(application({**SITE, "archive.directory": "/PRIVATE/other"}))
        for role in Role:
            self.blocked(self.check(role), Reason.ARCHIVE_MISMATCH)

    def test_resolver_disagreement(self):
        with patch.object(deployment, "resolve_compressor_settings",
                          return_value=deployment.resolve_compressor_settings(
                              cli={"archive_dir": "/other"})):
            self.blocked(self.check(), Reason.ARCHIVE_MISMATCH)

    def test_shared_scalar_validation_and_sanitization(self):
        for bad in ('capture.gateway="-PRIVATE"', "capture.port=99999",
                    'authentication.PRIVATE="PRIVATE"', "compression.remove_original=true"):
            self.config.write_text(bad)
            for role in Role:
                self.blocked(self.check(role), Reason.CONFIG_INVALID)

    def test_role_specific_cross_setting_validation(self):
        self.config.write_text(application(SITE) + "reconnect.max_delay_seconds=1")
        self.blocked(self.check(), Reason.CONFIG_INVALID)
        self.assertEqual(self.check(Role.COMPRESSOR).readiness, Readiness.READY)

    def test_finite_retry_budget_blocks_collector(self):
        self.config.write_text(application({**SITE, "reconnect.max_retries": 1}))
        self.blocked(self.check(), Reason.FINITE_RETRY_BUDGET)

    def test_disabled_capture_idle_watchdog(self):
        self.config.write_text(application({**SITE, "watchdog.capture_idle_seconds": 0}))
        self.blocked(self.check(), Reason.CAPTURE_IDLE_DISABLED)

    def test_disabled_accepted_record_watchdog(self):
        self.config.write_text(application({**SITE, "watchdog.accepted_record_seconds": 0.0}))
        self.blocked(self.check(), Reason.ACCEPTED_RECORD_DISABLED)

    def test_collector_invariants_accumulate_without_blocking_compressor(self):
        self.config.write_text(application({
            **SITE, "reconnect.max_retries": 5,
            "watchdog.capture_idle_seconds": 0, "watchdog.accepted_record_seconds": 0,
        }))
        report = self.check()
        self.assertEqual({c.reason for c in report.checks}, {
            Reason.POLICY_VALID, Reason.FINITE_RETRY_BUDGET,
            Reason.CAPTURE_IDLE_DISABLED, Reason.ACCEPTED_RECORD_DISABLED,
        })
        self.assertEqual(self.check(Role.COMPRESSOR).readiness, Readiness.READY)

    def test_unlimited_retries_and_positive_fractional_watchdogs(self):
        self.config.write_text(application({
            **SITE, "reconnect.max_retries": 0,
            "watchdog.capture_idle_seconds": 0.25, "watchdog.accepted_record_seconds": 0.5,
        }))
        self.assertEqual(self.check().readiness, Readiness.READY)

    def test_compressor_allows_archive_only(self):
        self.config.write_text(application({"archive.directory": ARCHIVE}))
        with patch.object(deployment, "resolve_collector_settings", side_effect=AssertionError):
            self.assertEqual(self.check(Role.COMPRESSOR).readiness, Readiness.READY)

    def test_multiple_configuration_issues_preserved(self):
        self.config.write_text('archive.directory="/other"\nauthentication.key_file="relative"')
        result = self.check()
        self.assertEqual({c.reason for c in result.checks}, {
            Reason.POLICY_VALID, Reason.GATEWAY_REQUIRED, Reason.USER_REQUIRED,
            Reason.PORT_REQUIRED, Reason.INTERFACE_REQUIRED, Reason.MAC_REQUIRED,
            Reason.ARCHIVE_MISMATCH, Reason.KEY_PATH_INVALID,
        })

    def test_only_two_document_reads_per_role(self):
        original = io.open

        def read_document(path, mode, *args, **kwargs):
            self.assertIn(path, (self.config, self.policy))
            self.assertEqual(mode, "rb")
            return original(path, mode, *args, **kwargs)

        for role in Role:
            with ExitStack() as stack:
                for target in ("builtins.open", "os.open", "os.mkdir", "os.chmod",
                               "os.unlink", "os.rename", "os.replace", "os.stat", "os.lstat",
                               "socket.socket", "socket.getaddrinfo", "subprocess.Popen",
                               "fcntl.flock"):
                    stack.enter_context(patch(target, side_effect=AssertionError))
                opened = stack.enter_context(patch("io.open", side_effect=read_document))
                self.assertEqual(self.check(role).readiness, Readiness.READY)
                self.assertCountEqual([c.args[0] for c in opened.call_args_list],
                                      [self.policy, self.config])


class AggregationTests(unittest.TestCase):
    good = Check(Reason.CONFIG_VALID, Readiness.READY, Retry.NONE)
    temporary = Check(Reason.PREREQUISITE_UNAVAILABLE, Readiness.BLOCKED, Retry.AUTOMATIC)
    unknown = Check(Reason.EVIDENCE_UNAVAILABLE, Readiness.UNKNOWN, Retry.AUTOMATIC)
    permanent = Check(Reason.CONFIG_INVALID, Readiness.BLOCKED, Retry.OPERATOR)

    def test_unsafe_can_be_retryable(self):
        result = Report((self.good, self.temporary))
        self.assertEqual(result.readiness, Readiness.BLOCKED)
        self.assertEqual(result.retry, Retry.AUTOMATIC)

    def test_unknown_never_permits_startup(self):
        result = Report((self.good, self.unknown))
        self.assertEqual(result.readiness, Readiness.UNKNOWN)
        self.assertEqual(result.retry, Retry.AUTOMATIC)

    def test_permanent_failure_dominates_in_every_order(self):
        checks = (self.good, self.unknown, self.temporary, self.permanent)
        expected = Report(checks)
        for ordering in itertools.permutations(checks):
            result = Report(ordering)
            self.assertEqual(result, expected)
            self.assertCountEqual(result.checks, checks)
            self.assertEqual(result.readiness, Readiness.BLOCKED)
            self.assertEqual(result.retry, Retry.OPERATOR)

    def test_snapshot_is_immutable_and_preserves_duplicates(self):
        checks = [self.good, self.good]
        result = Report(checks)
        checks.clear()
        self.assertEqual(result.checks, (self.good, self.good))
        with self.assertRaises(FrozenInstanceError):
            result.checks[0].retry = Retry.OPERATOR

    def test_empty_report_rejected(self):
        with self.assertRaises(ValueError):
            Report(())

    def test_permanent_reason_cannot_claim_ready_or_retryable(self):
        self.assertEqual(self.permanent.diagnostic, "config_invalid: blocked, retry=operator")
        with self.assertRaises(ValueError):
            Check(Reason.CONFIG_INVALID, Readiness.READY, Retry.NONE)
        with self.assertRaises(ValueError):
            Check(Reason.ARCHIVE_MISMATCH, Readiness.BLOCKED, Retry.AUTOMATIC)

    def test_independent_retry_priority(self):
        unknown = Check(Reason.EVIDENCE_UNAVAILABLE, Readiness.UNKNOWN, Retry.OPERATOR)
        result = Report((self.temporary, unknown))
        self.assertEqual(result.readiness, Readiness.BLOCKED)
        self.assertEqual(result.retry, Retry.OPERATOR)

    def test_invalid_codes_or_dispositions(self):
        with self.assertRaises(TypeError):
            Check("PRIVATE", Readiness.UNKNOWN, Retry.OPERATOR)
        with self.assertRaises(ValueError):
            Check(Reason.CONFIG_VALID, Readiness.READY, Retry.AUTOMATIC)
        with self.assertRaises(ValueError):
            Check(Reason.CONFIG_INVALID, Readiness.BLOCKED, Retry.NONE)
