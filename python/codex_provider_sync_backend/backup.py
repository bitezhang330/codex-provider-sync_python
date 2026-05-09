from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .constants import DB_FILE_BASENAME, default_backup_root
from .session_files import SessionChange, restore_session_changes, session_change_to_manifest_entry


def _timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")[:-3] + "Z"


def _dir_size(root: Path) -> int:
    total = 0
    for file_path in root.rglob("*"):
        if file_path.is_file():
            total += file_path.stat().st_size
    return total


def _managed_backup_dirs(codex_home: Path) -> list[Path]:
    root = default_backup_root(codex_home)
    if not root.exists():
        return []
    backups: list[Path] = []
    for directory in root.iterdir():
        if not directory.is_dir():
            continue
        metadata_path = directory / "metadata.json"
        if not metadata_path.exists():
            continue
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if metadata.get("namespace") == "provider-sync":
            backups.append(directory)
    return sorted(backups, key=lambda path: path.name)


def get_backup_summary(codex_home: Path) -> dict[str, Any]:
    backups = _managed_backup_dirs(codex_home)
    return {
        "count": len(backups),
        "totalBytes": sum(_dir_size(backup) for backup in backups),
    }


def create_backup(
    codex_home: Path,
    target_provider: str,
    session_changes: list[SessionChange],
    config_path: Path,
    config_backup_text: str | None = None,
) -> Path:
    backup_dir = default_backup_root(codex_home) / _timestamp()
    backup_dir.mkdir(parents=True, exist_ok=False)

    if config_path.exists():
        config_dir = backup_dir / "config"
        config_dir.mkdir()
        (config_dir / "config.toml").write_text(
            config_backup_text if config_backup_text is not None else config_path.read_text(encoding="utf-8"),
            encoding="utf-8",
        )

    db_path = codex_home / DB_FILE_BASENAME
    if db_path.exists():
        db_dir = backup_dir / "db"
        db_dir.mkdir()
        shutil.copy2(db_path, db_dir / DB_FILE_BASENAME)

    manifest_entries = [session_change_to_manifest_entry(change) for change in session_changes]
    (backup_dir / "sessions-manifest.json").write_text(
        json.dumps(manifest_entries, indent=2),
        encoding="utf-8",
    )
    metadata = {
        "version": 1,
        "namespace": "provider-sync",
        "codexHome": str(codex_home),
        "targetProvider": target_provider,
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "changedSessionFiles": len(session_changes),
    }
    (backup_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return backup_dir


def update_session_backup_manifest(backup_dir: Path, applied_changes: list[SessionChange]) -> None:
    entries = [session_change_to_manifest_entry(change) for change in applied_changes]
    (backup_dir / "sessions-manifest.json").write_text(json.dumps(entries, indent=2), encoding="utf-8")


def restore_backup(
    backup_dir: Path,
    codex_home: Path,
    restore_config: bool = True,
    restore_database: bool = True,
    restore_sessions: bool = True,
) -> dict[str, Any]:
    metadata = json.loads((backup_dir / "metadata.json").read_text(encoding="utf-8"))
    if restore_config and (backup_dir / "config" / "config.toml").exists():
        shutil.copy2(backup_dir / "config" / "config.toml", codex_home / "config.toml")
    if restore_database and (backup_dir / "db" / DB_FILE_BASENAME).exists():
        shutil.copy2(backup_dir / "db" / DB_FILE_BASENAME, codex_home / DB_FILE_BASENAME)
    if restore_sessions and (backup_dir / "sessions-manifest.json").exists():
        entries = json.loads((backup_dir / "sessions-manifest.json").read_text(encoding="utf-8"))
        restore_session_changes(entries)
    return {
        "codexHome": str(codex_home),
        "targetProvider": metadata.get("targetProvider"),
    }


def prune_backups(codex_home: Path, keep_count: int) -> dict[str, Any]:
    if keep_count < 0:
        raise ValueError("keep_count must be zero or greater")
    backups = _managed_backup_dirs(codex_home)
    to_delete = backups[: max(0, len(backups) - keep_count)]
    freed_bytes = sum(_dir_size(backup) for backup in to_delete)
    for backup in to_delete:
        shutil.rmtree(backup)
    return {
        "backupRoot": str(default_backup_root(codex_home)),
        "deletedCount": len(to_delete),
        "remainingCount": len(backups) - len(to_delete),
        "freedBytes": freed_bytes,
    }
