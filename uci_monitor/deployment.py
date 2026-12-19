"""Deployment policy and deterministic configuration checks. No startup authority."""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Tuple
from uuid import UUID

from .config import (
    ConfigurationError, parse_config, read_toml,
    resolve_collector_settings, resolve_compressor_settings,
)


class Role(Enum):
    COLLECTOR = "collector"
    COMPRESSOR = "compressor"


class Readiness(Enum):
    READY = "ready"
    UNKNOWN = "unknown"
    BLOCKED = "blocked"


class Retry(Enum):
    NONE = "none"
    AUTOMATIC = "automatic"
    OPERATOR = "operator"


class Reason(Enum):
    POLICY_VALID = "policy_valid"
    POLICY_INVALID = "policy_invalid"
    CONFIG_VALID = "config_valid"
    CONFIG_INVALID = "config_invalid"
    ARCHIVE_REQUIRED = "archive_required"
    ARCHIVE_PATH_INVALID = "archive_path_invalid"
    ARCHIVE_MISMATCH = "archive_mismatch"
    GATEWAY_REQUIRED = "gateway_required"
    INTERFACE_REQUIRED = "interface_required"
    MAC_REQUIRED = "mac_required"
    PORT_REQUIRED = "port_required"
    USER_REQUIRED = "user_required"
    KEY_REQUIRED = "key_required"
    KEY_PATH_INVALID = "key_path_invalid"
    FINITE_RETRY_BUDGET = "finite_retry_budget"
    CAPTURE_IDLE_DISABLED = "capture_idle_disabled"
    ACCEPTED_RECORD_DISABLED = "accepted_record_disabled"
    FILESYSTEM_READ_ONLY = "filesystem_read_only"
    CAPACITY_VALID = "capacity_valid"
    CAPACITY_BYTES_LOW = "capacity_bytes_low"
    CAPACITY_INODES_LOW = "capacity_inodes_low"
    CAPACITY_EVIDENCE_INVALID = "capacity_evidence_invalid"
    DIRECTORY_SAFETY_VALID = "directory_safety_valid"
    CREDENTIAL_EVIDENCE_INVALID = "credential_evidence_invalid"
    SERVICE_PRIVILEGE_MISMATCH = "service_privilege_mismatch"
    SERVICE_IDENTITY_INVALID = "service_identity_invalid"
    SERVICE_IDENTITY_MISMATCH = "service_identity_mismatch"
    ARCHIVE_OWNER_MISMATCH = "archive_owner_mismatch"
    ARCHIVE_GROUP_MISMATCH = "archive_group_mismatch"
    ARCHIVE_MODE_INVALID = "archive_mode_invalid"
    ANCESTOR_OWNER_INVALID = "ancestor_owner_invalid"
    ANCESTOR_WRITABLE = "ancestor_writable"
    PATH_SYMLINK = "path_symlink"
    PATH_NOT_DIRECTORY = "path_not_directory"
    DIRECTORY_MISSING = "directory_missing"
    FALLBACK_OWNER_INVALID = "fallback_owner_invalid"
    FALLBACK_WRITABLE = "fallback_writable"
    ACCESS_RESULT_INVALID = "access_result_invalid"
    ACCESS_UNAVAILABLE = "access_unavailable"
    ACCESS_DENIED = "access_denied"
    ADMINISTRATIVE_DENIAL = "administrative_denial"
    TEMPORARY_RESTRICTION = "temporary_restriction"
    DIRECTORY_EVIDENCE_INVALID = "directory_evidence_invalid"
    STORAGE_IDENTITY_VALID = "storage_identity_valid"
    NATIVE_PLATFORM_UNSUPPORTED = "native_platform_unsupported"
    NATIVE_FACILITY_UNSUPPORTED = "native_facility_unsupported"
    FDINFO_INVALID = "fdinfo_invalid"
    ACQUISITION_CLEANUP_FAILED = "acquisition_cleanup_failed"
    ACQUISITION_LIMIT_EXCEEDED = "acquisition_limit_exceeded"
    MOUNT_ABSENT = "mount_absent"
    MOUNT_UNEXPECTED = "mount_unexpected"
    MOUNT_SUBDIRECTORY = "mount_subdirectory"
    MOUNT_AMBIGUOUS = "mount_ambiguous"
    MOUNTINFO_INVALID = "mountinfo_invalid"
    EVIDENCE_INCONSISTENT = "evidence_inconsistent"
    FILESYSTEM_TYPE_MISMATCH = "filesystem_type_mismatch"
    UUID_UNAVAILABLE = "uuid_unavailable"
    UUID_INVALID = "uuid_invalid"
    UUID_MISMATCH = "uuid_mismatch"
    PREREQUISITE_UNAVAILABLE = "prerequisite_unavailable"
    EVIDENCE_UNAVAILABLE = "evidence_unavailable"


@dataclass(frozen=True)
class Check:
    """Only stable codes are exposed. No arbitrary diagnostic text or values."""

    reason: Reason
    readiness: Readiness
    retry: Retry

    def __post_init__(self):
        if not (isinstance(self.reason, Reason) and isinstance(self.readiness, Readiness)
                and isinstance(self.retry, Retry)):
            raise TypeError("Expected deployment result codes")
        if self.reason in (Reason.CONFIG_VALID, Reason.POLICY_VALID,
                           Reason.STORAGE_IDENTITY_VALID, Reason.DIRECTORY_SAFETY_VALID,
                           Reason.CAPACITY_VALID):
            valid = self.readiness is Readiness.READY and self.retry is Retry.NONE
        elif self.reason in (Reason.MOUNT_ABSENT, Reason.ACCESS_DENIED,
                             Reason.TEMPORARY_RESTRICTION, Reason.CAPACITY_BYTES_LOW,
                             Reason.CAPACITY_INODES_LOW, Reason.FILESYSTEM_READ_ONLY):
            valid = self.readiness is Readiness.BLOCKED and self.retry is Retry.AUTOMATIC
        elif self.reason in (Reason.MOUNT_AMBIGUOUS, Reason.EVIDENCE_INCONSISTENT,
                             Reason.UUID_UNAVAILABLE, Reason.ACCESS_UNAVAILABLE):
            valid = self.readiness is Readiness.UNKNOWN and self.retry is Retry.AUTOMATIC
        elif self.reason in (Reason.NATIVE_PLATFORM_UNSUPPORTED, Reason.NATIVE_FACILITY_UNSUPPORTED,
                             Reason.FDINFO_INVALID, Reason.ACQUISITION_CLEANUP_FAILED,
                             Reason.ACQUISITION_LIMIT_EXCEEDED, Reason.MOUNTINFO_INVALID,
                             Reason.UUID_INVALID, Reason.CREDENTIAL_EVIDENCE_INVALID,
                             Reason.ACCESS_RESULT_INVALID,
                             Reason.DIRECTORY_EVIDENCE_INVALID, Reason.CAPACITY_EVIDENCE_INVALID):
            valid = self.readiness is Readiness.UNKNOWN and self.retry is Retry.OPERATOR
        elif self.reason in (Reason.PREREQUISITE_UNAVAILABLE, Reason.EVIDENCE_UNAVAILABLE):
            valid = self.readiness is not Readiness.READY and self.retry is not Retry.NONE
        else:
            # Configuration errors and confirmed mismatches require correction.
            valid = self.readiness is Readiness.BLOCKED and self.retry is Retry.OPERATOR
        if not valid:
            raise ValueError("Inconsistent readiness result")

    @property
    def diagnostic(self):
        return f"{self.reason.value}: {self.readiness.value}, retry={self.retry.value}"


@dataclass(frozen=True)
class Report:
    """Aggregate supplied checks only. Preserve duplicates and ignore input order."""

    checks: Tuple[Check, ...]

    def __post_init__(self):
        ordered = tuple(sorted(self.checks, key=lambda c: (
            c.reason.value, c.readiness.value, c.retry.value,
        )))
        if not ordered:
            raise ValueError("At least one readiness check is required")
        object.__setattr__(self, "checks", ordered)

    @property
    def readiness(self):
        if any(c.readiness is Readiness.BLOCKED for c in self.checks):
            return Readiness.BLOCKED
        if any(c.readiness is Readiness.UNKNOWN for c in self.checks):
            return Readiness.UNKNOWN
        return Readiness.READY

    @property
    def retry(self):
        if any(c.retry is Retry.OPERATOR for c in self.checks):
            return Retry.OPERATOR
        if any(c.retry is Retry.AUTOMATIC for c in self.checks):
            return Retry.AUTOMATIC
        return Retry.NONE


def _blocked(reason):
    return Check(reason, Readiness.BLOCKED, Retry.OPERATOR)


def _absolute(text):
    # Inspect the original spelling before pathlib drops dots or extra separators.
    return (isinstance(text, str) and text.startswith("/") and text.isprintable()
            and all(part not in ("", ".", "..") for part in text[1:].split("/")))


def filesystem_uuid(value):
    """Only non-nil hyphenated hexadecimal UUIDs, independent of UUID version."""
    if isinstance(value, str) and len(value) == 36 and value.isascii():
        try:
            parsed = UUID(value)
        except ValueError:
            pass
        else:
            if parsed.int and str(parsed) == value.lower():
                return str(parsed)
    raise ConfigurationError("Invalid filesystem UUID")


@dataclass(frozen=True, repr=False)
class DeploymentPolicy:
    archive_directory: Path
    mountpoint: Path
    filesystem_type: str
    filesystem_uuid: str
    minimum_available_bytes: int
    minimum_available_inodes: int

    def __post_init__(self):
        if not isinstance(self.archive_directory, Path) or not _absolute(
            str(self.archive_directory)
        ):
            raise ConfigurationError("Invalid deployment archive directory")
        if self.mountpoint not in (Path("/"), self.archive_directory):
            raise ConfigurationError("Expected root or the exact archive mountpoint")
        for minimum in (self.minimum_available_bytes, self.minimum_available_inodes):
            if type(minimum) is not int or minimum <= 0:
                raise ConfigurationError("Expected positive integer capacity thresholds")
        if self.filesystem_type != "ext4":
            raise ConfigurationError("Unsupported deployment filesystem type")
        object.__setattr__(self, "filesystem_uuid", filesystem_uuid(self.filesystem_uuid))


def _selection(path):
    if not isinstance(path, (str, Path)) or not _absolute(str(path)):
        raise ConfigurationError("Expected an explicit absolute deployment file path")
    return Path(path)


def load_policy(path: Path) -> DeploymentPolicy:
    """Read only the selected deployment policy. Ownership checks are deferred."""
    document = read_toml(_selection(path))
    storage = document.get("storage")
    if set(document) != {"storage"} or not isinstance(storage, dict):
        raise ConfigurationError("Expected only the storage table")
    if set(storage) != {
        "archive_directory", "mountpoint", "filesystem_type", "filesystem_uuid",
        "minimum_available_bytes", "minimum_available_inodes",
    }:
        raise ConfigurationError("Invalid deployment storage fields")
    mount = storage["mountpoint"]
    if not _absolute(storage["archive_directory"]) or (mount != "/" and not _absolute(mount)):
        raise ConfigurationError("Invalid deployment storage paths")
    return DeploymentPolicy(Path(storage["archive_directory"]), Path(mount),
                            storage["filesystem_type"], storage["filesystem_uuid"],
                            storage["minimum_available_bytes"], storage["minimum_available_inodes"])


_SITE_FIELDS = {
    "gateway": Reason.GATEWAY_REQUIRED,
    "interface": Reason.INTERFACE_REQUIRED,
    "mac": Reason.MAC_REQUIRED,
    "port": Reason.PORT_REQUIRED,
    "user": Reason.USER_REQUIRED,
    "key_file": Reason.KEY_REQUIRED,
}


def _application_checks(document, base, role, policy):
    """Evaluate the exact file snapshot used by the shared application resolvers."""
    try:
        overrides = parse_config(document, base)
    except ConfigurationError:
        return [_blocked(Reason.CONFIG_INVALID)]

    issues = []
    if "archive_dir" not in overrides:
        issues.append(_blocked(Reason.ARCHIVE_REQUIRED))
    elif not _absolute(document["archive"]["directory"]):
        issues.append(_blocked(Reason.ARCHIVE_PATH_INVALID))

    if role is Role.COLLECTOR:
        for name, reason in _SITE_FIELDS.items():
            if name not in overrides:
                issues.append(_blocked(reason))
        if "key_file" in overrides and not _absolute(document["authentication"]["key_file"]):
            issues.append(_blocked(Reason.KEY_PATH_INVALID))

    # Both services use a single file with no site or path overrides. The
    # compressor never needs collector-only settings or credential access.
    directories = set()
    try:
        if "archive_dir" in overrides:
            directories.add(resolve_compressor_settings(overrides).archive_dir)
        if role is Role.COLLECTOR:
            collector = resolve_collector_settings(overrides)
            directories.add(collector.archive_dir)
            if collector.max_retries != 0:
                issues.append(_blocked(Reason.FINITE_RETRY_BUDGET))
            if collector.capture_idle_timeout <= 0:
                issues.append(_blocked(Reason.CAPTURE_IDLE_DISABLED))
            if collector.accepted_record_timeout <= 0:
                issues.append(_blocked(Reason.ACCEPTED_RECORD_DISABLED))
    except ConfigurationError:
        issues.append(_blocked(Reason.CONFIG_INVALID))

    if "archive_dir" in overrides and policy is not None:
        if any(directory != policy.archive_directory for directory in directories):
            issues.append(_blocked(Reason.ARCHIVE_MISMATCH))
    return issues or [Check(Reason.CONFIG_VALID, Readiness.READY, Retry.NONE)]


def check_configuration(role: Role, config_path: Path, policy_path: Path) -> Report:
    """Read two explicit documents. No key, archive or environment probes."""
    if not isinstance(role, Role):
        raise ValueError("Unknown deployment role")
    try:
        policy = load_policy(policy_path)
    except ConfigurationError:
        policy = None
        checks = [_blocked(Reason.POLICY_INVALID)]
    else:
        checks = [Check(Reason.POLICY_VALID, Readiness.READY, Retry.NONE)]

    try:
        selected = _selection(config_path)
        document = read_toml(selected)
    except ConfigurationError:
        checks.append(_blocked(Reason.CONFIG_INVALID))
    else:
        checks.extend(_application_checks(document, selected.parent, role, policy))
    return Report(tuple(checks))
