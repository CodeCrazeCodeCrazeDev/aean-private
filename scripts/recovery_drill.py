"""Create and verify local encrypted AEAN business-store recovery drills."""
from __future__ import annotations

import argparse
import getpass
import json
from pathlib import Path

from ops.recovery import (StoreSpec, create_encrypted_backup,
                          restore_encrypted_backup,
                          sqlite_migration_rollback_drill)


def _inventory(path: Path) -> list[StoreSpec]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("inventory must be a JSON array")
    return [StoreSpec.from_mapping(row) for row in data]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    backup = sub.add_parser("backup")
    backup.add_argument("--inventory", type=Path, required=True)
    backup.add_argument("--out", type=Path, required=True)
    backup.add_argument("--rpo-seconds", type=float, required=True)
    restore = sub.add_parser("restore")
    restore.add_argument("--backup", type=Path, required=True)
    restore.add_argument("--target", type=Path, required=True)
    restore.add_argument("--rto-seconds", type=float, required=True)
    rollback = sub.add_parser("rollback-probe")
    rollback.add_argument("--database", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.command == "backup":
        first = getpass.getpass("Backup passphrase: ")
        second = getpass.getpass("Confirm passphrase: ")
        if first != second:
            raise SystemExit("passphrases do not match")
        result = create_encrypted_backup(
            args.out, _inventory(args.inventory), first,
            rpo_objective_seconds=args.rpo_seconds)
    elif args.command == "restore":
        secret = getpass.getpass("Backup passphrase: ")
        result = restore_encrypted_backup(
            args.backup, args.target, secret,
            rto_objective_seconds=args.rto_seconds)
    else:
        result = sqlite_migration_rollback_drill(args.database)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
