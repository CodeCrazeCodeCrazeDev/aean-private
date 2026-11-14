"""Safely rotate the localhost cockpit passphrase.

The new value is read from a hidden terminal prompt, never from a command-line
argument.  Existing browser sessions are invalidated and an existing console
configuration is preserved as a timestamped backup.

    PYTHONPATH=. python -m scripts.reset_cockpit_passphrase
"""
from __future__ import annotations

import argparse
import getpass

from cockpit import CockpitSettings, rotate_console_passphrase


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--private", default="data/private",
        help="private cockpit directory (default: data/private)")
    args = parser.parse_args()

    first = getpass.getpass("New AEAN cockpit passphrase: ")
    second = getpass.getpass("Confirm new passphrase: ")
    if first != second:
        parser.error("passphrases do not match")
    try:
        backup = rotate_console_passphrase(
            CockpitSettings(private_dir=args.private), first)
    except ValueError as exc:
        parser.error(str(exc))

    print("AEAN cockpit passphrase rotated; existing sessions invalidated.")
    if backup:
        print(f"Previous configuration backup: {backup}")
    else:
        print("No previous console configuration existed; no backup created.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
