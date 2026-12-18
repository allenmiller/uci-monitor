"""Shared TOML and CLI settings. Files are always selected explicitly."""

import math
import re
from dataclasses import dataclass, fields
from datetime import date as Date, timedelta
from decimal import Decimal, DecimalException
from pathlib import Path
from types import MappingProxyType
from typing import Mapping, Optional


class ConfigurationError(ValueError):
    """A configuration diagnostic safe to display without source text."""


@dataclass(frozen=True, repr=False)
class CollectorSettings:
    gateway: str = "Wyatt-Cloud-Gateway-Ultra"
    interface: str = "eth4"
    mac: str = "d0:21:f9:00:14:60"
    port: int = 8080
    user: str = "root"
    key_file: Path = Path("secrets/uci_authkey")
    archive_dir: Path = Path("data/telemetry")
    count: int = 0
    no_archive: bool = False
    no_fsync: bool = False
    no_reconnect: bool = False
    retry_initial_delay: float = 5.0
    retry_max_delay: float = 60.0
    retry_reset_after: float = 300.0
    max_retries: int = 0
    capture_idle_timeout: float = 120.0
    accepted_record_timeout: float = 300.0
    gap_threshold: Decimal = Decimal(60)


@dataclass(frozen=True, repr=False)
class CompressorSettings:
    archive_dir: Path
    date: Optional[Date] = None
    dry_run: bool = False
    remove_original: bool = False
    grace_hours: float = 24.0
    level: int = 6
    verbose: bool = False


# The complete file allowlist. CLI-only controls never enter this mapping.
_SECTIONS = {
    "capture": {
        "gateway": "gateway", "interface": "interface", "mac": "mac",
        "port": "port", "user": "user",
    },
    "authentication": {"key_file": "key_file"},
    "archive": {"directory": "archive_dir"},
    "reconnect": {
        "initial_delay_seconds": "retry_initial_delay",
        "max_delay_seconds": "retry_max_delay",
        "reset_after_seconds": "retry_reset_after",
        "max_retries": "max_retries",
    },
    "watchdog": {
        "capture_idle_seconds": "capture_idle_timeout",
        "accepted_record_seconds": "accepted_record_timeout",
    },
    "observation": {"gap_threshold_seconds": "gap_threshold"},
    "compression": {"grace_hours": "grace_hours", "level": "level"},
}
_LABELS = {
    dest: f"{section}.{key}"
    for section, keys in _SECTIONS.items()
    for key, dest in keys.items()
}
ConfigOverrides = Mapping[str, object]


def _timing(name, value, label):
    # Decimal first, including the sign check before any float underflow.
    if type(value) not in (int, Decimal, float):
        raise ConfigurationError(f"{label} requires a number")
    if name == "gap_threshold" and type(value) is float:
        raise ConfigurationError(f"{label} requires exact decimal seconds")
    number = Decimal(str(value)) if type(value) is float else Decimal(value)
    if not number.is_finite() or number < 0:
        raise ConfigurationError(f"{label} must be finite and nonnegative")
    if name == "gap_threshold":
        return number

    converted = float(number)
    if not math.isfinite(converted):
        raise ConfigurationError(f"{label} exceeds the supported range")
    if name in ("capture_idle_timeout", "accepted_record_timeout"):
        return max(converted, 1e-9) if number else 0.0
    if name == "grace_hours":
        # Ensure both elapsed-second comparisons and duration arithmetic are safe.
        if number and not converted:
            raise ConfigurationError(f"{label} is too small")
        try:
            duration = timedelta(hours=converted)
        except OverflowError:
            raise ConfigurationError(f"{label} exceeds the duration range") from None
        if number and not duration:
            raise ConfigurationError(f"{label} is below duration resolution")
    elif converted <= 0:
        raise ConfigurationError(f"{label} must be positive")
    return converted


def _validate(name, value):
    """Validate one TOML value or typed CLI override."""
    label = _LABELS.get(name, name)
    if name in ("key_file", "archive_dir"):
        if isinstance(value, Path):
            value = str(value)
        if type(value) is not str or not value or "\0" in value:
            raise ConfigurationError(f"{label} requires a nonempty path")
        return Path(value)

    if name in ("gateway", "interface", "mac", "user"):
        if type(value) is not str:
            raise ConfigurationError(f"{label} requires a string")
        if not value.strip() or not value.isprintable():
            raise ConfigurationError(f"{label} requires printable text")
        if name in ("gateway", "user", "interface") and value.startswith("-"):
            raise ConfigurationError(f"{label} cannot start with a dash")
        # SSH can interpolate destination fields into local configuration commands.
        # Preserve colons, brackets and IPv6 scope markers in host names.
        if name in ("gateway", "user") and re.search(r"""[\s@'"\\`$;&|<>()]""", value):
            raise ConfigurationError(f"{label} must be a single safe name or address")
        if name == "mac" and not re.fullmatch(
            r"(?:[a-fA-F0-9]{2}:){5}[a-fA-F0-9]{2}", value
        ):
            raise ConfigurationError(f"{label} requires six colon-separated hex octets")
        return value

    if name in ("count", "max_retries", "port", "level"):
        if type(value) is not int or value < 0:
            raise ConfigurationError(f"{label} requires a nonnegative integer")
        if name == "port" and not 1 <= value <= 65535:
            raise ConfigurationError(f"{label} must be between 1 and 65535")
        if name == "level" and value > 9:
            raise ConfigurationError(f"{label} must be between 0 and 9")
        return value

    if name == "date":
        if type(value) is not Date:
            raise ConfigurationError("date requires a UTC calendar date")
        return value
    if name in ("no_archive", "no_fsync", "no_reconnect", "dry_run", "remove_original", "verbose"):
        if type(value) is not bool:
            raise ConfigurationError(f"{label} requires a boolean")
        return value
    return _timing(name, value, label)


def load_config(path: Path) -> ConfigOverrides:
    """Return sparse, validated overrides keyed by application destination."""
    selected = _selected_path(path)
    return parse_config(read_toml(selected), selected.parent)


def _selected_path(path):
    # Keep '..' and symlink components intact, including in the selection.
    selected = Path(path)
    if selected.is_absolute():
        return selected
    try:
        return Path.cwd() / selected
    except OSError:
        raise ConfigurationError("Unable to read the selected TOML file") from None


def read_toml(path: Path) -> dict:
    """Read a single document with exact decimals and sanitized errors."""
    try:
        import tomllib
    except ImportError:
        raise ConfigurationError("TOML loading requires Python 3.11 or newer") from None

    try:
        with path.open("rb") as source:
            return tomllib.load(source, parse_float=Decimal)
    except tomllib.TOMLDecodeError as exc:
        location = ""
        if hasattr(exc, "lineno") and hasattr(exc, "colno"):
            location = f" at line {exc.lineno}, column {exc.colno}"
        raise ConfigurationError("Invalid TOML" + location) from None
    except (OSError, UnicodeError):
        raise ConfigurationError("Unable to read the selected TOML file") from None
    except (ValueError, DecimalException, OverflowError, RecursionError):
        raise ConfigurationError("Invalid or unsupported TOML value") from None


def parse_config(document: dict, base: Path) -> ConfigOverrides:
    """Validate a parsed application document without rereading its source."""
    overrides = {}
    for section, entries in document.items():
        if section not in _SECTIONS:
            raise ConfigurationError("Unsupported configuration section")
        if type(entries) is not dict:
            raise ConfigurationError(f"{section} requires a table")
        for key, value in entries.items():
            if key not in _SECTIONS[section]:
                raise ConfigurationError(f"Unsupported setting in {section}")
            name = _SECTIONS[section][key]
            checked = _validate(name, value)
            if isinstance(checked, Path):
                checked = base / checked
            overrides[name] = checked
    return MappingProxyType(overrides)


def _merge(settings_type, config, cli):
    """Project the shared document onto one program, then overlay explicit CLI values."""
    allowed = {field.name for field in fields(settings_type)}
    merged = {}
    if config is not None:
        for name, value in config.items():
            if name not in _LABELS:
                raise ConfigurationError("Unsupported configuration setting")
            # Also guard callers passing a hand-built mapping. Loaded paths are
            # already absolute, so no working-directory rebasing is appropriate.
            checked = _validate(name, value)
            if isinstance(checked, Path) and not checked.is_absolute():
                raise ConfigurationError(f"{_LABELS[name]} requires a loaded path")
            if name in allowed:
                merged[name] = checked
    if cli is not None:
        for name, value in cli.items():
            if name not in allowed:
                raise ConfigurationError("Unsupported command-line setting")
            merged[name] = _validate(name, value)
    return merged


def resolve_collector_settings(
    config: Optional[ConfigOverrides] = None, cli: Optional[Mapping] = None
) -> CollectorSettings:
    """Combine load_config output with explicitly supplied typed CLI values."""
    settings = CollectorSettings(**_merge(CollectorSettings, config, cli))
    if settings.retry_max_delay < settings.retry_initial_delay:
        raise ConfigurationError(
            "reconnect.max_delay_seconds must be at least reconnect.initial_delay_seconds"
        )
    return settings


def resolve_compressor_settings(
    config: Optional[ConfigOverrides] = None, cli: Optional[Mapping] = None
) -> CompressorSettings:
    """Require an explicit directory, even when the collector has a default."""
    merged = _merge(CompressorSettings, config, cli)
    if "archive_dir" not in merged:
        raise ConfigurationError("Supply archive.directory or --archive-dir")
    return CompressorSettings(**merged)
