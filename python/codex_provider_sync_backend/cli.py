from __future__ import annotations

import argparse
import json
from typing import Any

from .constants import DEFAULT_BACKUP_RETENTION_COUNT
from .service import get_status, run_prune_backups, run_restore, run_switch, run_sync


def _print_json(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False))


def _keep_count(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            f"Invalid --keep value: {value}. Expected an integer."
        ) from error
    if parsed < 1:
        raise argparse.ArgumentTypeError(
            f"Invalid --keep value: {value}. Expected an integer greater than or equal to 1."
        )
    return parsed


def _prune_keep_count(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            f"Invalid --keep value: {value}. Expected an integer."
        ) from error
    if parsed < 0:
        raise argparse.ArgumentTypeError(
            f"Invalid --keep value: {value}. Expected an integer greater than or equal to 0."
        )
    return parsed


def main() -> None:
    parser = argparse.ArgumentParser(prog="codex-provider-backend")
    subparsers = parser.add_subparsers(dest="command", required=True)

    status = subparsers.add_parser("status")
    status.add_argument("--codex-home")

    sync = subparsers.add_parser("sync")
    sync.add_argument("--codex-home")
    sync.add_argument("--provider")
    sync.add_argument("--keep", type=_keep_count, default=DEFAULT_BACKUP_RETENTION_COUNT)

    switch = subparsers.add_parser("switch")
    switch.add_argument("provider")
    switch.add_argument("--codex-home")
    switch.add_argument("--keep", type=_keep_count, default=DEFAULT_BACKUP_RETENTION_COUNT)

    restore = subparsers.add_parser("restore")
    restore.add_argument("backup_dir")
    restore.add_argument("--codex-home")
    restore.add_argument("--no-config", action="store_true")
    restore.add_argument("--no-db", action="store_true")
    restore.add_argument("--no-sessions", action="store_true")

    prune = subparsers.add_parser("prune-backups")
    prune.add_argument("--codex-home")
    prune.add_argument("--keep", type=_prune_keep_count, default=DEFAULT_BACKUP_RETENTION_COUNT)

    args = parser.parse_args()
    if args.command == "status":
        _print_json(get_status(args.codex_home))
    elif args.command == "sync":
        _print_json(run_sync(args.codex_home, args.provider, keep_count=args.keep))
    elif args.command == "switch":
        _print_json(run_switch(args.codex_home, args.provider, args.keep))
    elif args.command == "restore":
        _print_json(
            run_restore(
                args.codex_home,
                args.backup_dir,
                restore_config=not args.no_config,
                restore_database=not args.no_db,
                restore_sessions=not args.no_sessions,
            )
        )
    elif args.command == "prune-backups":
        _print_json(run_prune_backups(args.codex_home, args.keep))


if __name__ == "__main__":
    main()
