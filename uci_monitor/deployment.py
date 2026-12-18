"""Deployment policy and deterministic configuration checks. No startup authority."""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Tuple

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
        if self.reason in (Reason.CONFIG_VALID, Reason.POLICY_VALID):
            valid = self.readiness is Readiness.READY and self.retry is Retry.NONE
        elif self.reason in (Reason.PREREQUISITE_UNAVAILABLE, Reason.EVIDENCE_UNAVAILABLE):
            valid = self.readiness is not Readiness.READY and self.retry is not Retry.NONE
        else:
            # Configuration errors require correction even during a temporary outage.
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


@dataclass(frozen=True, repr=False)
class DeploymentPolicy:
    archive_directory: Path

    def __post_init__(self):
        if not isinstance(self.archive_directory, Path) or not _absolute(
            str(self.archive_directory)
        ):
            raise ConfigurationError("Invalid deployment archive directory")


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
    if set(storage) != {"archive_directory"} or not _absolute(storage["archive_directory"]):
        raise ConfigurationError("Expected only an absolute storage.archive_directory")
    return DeploymentPolicy(Path(storage["archive_directory"]))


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
