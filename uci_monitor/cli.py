"""Shared command-line selection and error handling for the two applications."""

import argparse
import sys
from decimal import Decimal, InvalidOperation

from uci_monitor.config import ConfigurationError, load_config


def decimal_argument(text):
    """Preserve the sign and precision until the shared setting validation."""
    try:
        return Decimal(text)
    except InvalidOperation:
        raise argparse.ArgumentTypeError("expected a decimal number") from None


class SettingsParser(argparse.ArgumentParser):
    def __init__(self, **kwargs):
        super().__init__(argument_default=argparse.SUPPRESS, **kwargs)
        self.add_argument("--config", action="append", metavar="PATH",
                          help="Read one explicit TOML file before applying CLI overrides")

    def error(self, message):
        # argparse syntax diagnostics can echo arbitrary argument values.
        option = message.partition(":")[0]
        if option.startswith("argument --") and ":" in message:
            super().error(f"Invalid or missing value for {option}")
        super().error("Invalid arguments. See --help for supported options.")

    def settings(self, argv, resolve):
        argv = sys.argv[1:] if argv is None else list(argv)
        overrides = vars(self.parse_args(argv))
        paths = overrides.pop("config", [])
        if paths:
            if len(paths) != 1 or not paths[0]:
                super().error("Supply --config once with a nonempty path")
            # The collector supports historical abbreviations for other options.
            # argparse already rejected positional arguments and handled --help.
            if not any(arg.partition("=")[0] == "--config" for arg in argv):
                super().error("Spell --config in full")
        try:
            config = load_config(paths[0]) if paths else None
            return resolve(config, overrides)
        except ConfigurationError as exc:
            super().error(str(exc))
