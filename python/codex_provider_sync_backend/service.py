from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from .backup import (
    create_backup,
    get_backup_summary,
    prune_backups,
    restore_backup,
    update_session_backup_manifest,
)
from .config_file import (
    config_declares_provider,
    list_configured_provider_ids,
    read_config_text,
    read_current_provider_from_text,
    set_root_provider_in_text,
    write_config_text,
)
from .constants import DEFAULT_BACKUP_RETENTION_COUNT, DEFAULT_PROVIDER, default_backup_root, default_codex_home
from .session_files import apply_session_changes, collect_session_changes
from .sqlite_state import assert_sqlite_writable, read_sqlite_provider_counts, update_sqlite_provider


def _normalize_codex_home(codex_home: str | Path | None) -> Path:
    return Path(codex_home or os.environ.get("CODEX_HOME") or default_codex_home()).expanduser().resolve()


def _ensure_codex_home(codex_home: Path) -> None:
    if not codex_home.exists():
        raise FileNotFoundError(f"Codex home does not exist: {codex_home}")


def _encrypted_content_warning(counts: dict[str, dict[str, int]], target_provider: str) -> str | None:
    risky = sorted(
        {
            provider
            for scope in ("sessions", "archived_sessions")
            for provider, count in counts.get(scope, {}).items()
            if count > 0 and provider != target_provider
        }
    )
    if not risky:
        return None
    total = sum(sum(scope_counts.values()) for scope_counts in counts.values())
    return (
        f"Encrypted content warning: {total} rollout file(s) contain encrypted_content "
        f"from provider(s) {', '.join(risky)}."
    )


def get_status(codex_home: str | Path | None = None) -> dict[str, Any]:
    normalized_home = _normalize_codex_home(codex_home)
    _ensure_codex_home(normalized_home)
    config_text = read_config_text(normalized_home / "config.toml")
    current = read_current_provider_from_text(config_text)
    session_info = collect_session_changes(normalized_home, "__status_only__")
    sqlite_counts = read_sqlite_provider_counts(normalized_home)
    return {
        "codexHome": str(normalized_home),
        "currentProvider": current.provider,
        "currentProviderImplicit": current.implicit,
        "configuredProviders": list_configured_provider_ids(config_text),
        "rolloutCounts": session_info["providerCounts"],
        "lockedRolloutFiles": session_info["lockedPaths"],
        "encryptedContentCounts": session_info["encryptedContentCounts"],
        "encryptedContentWarning": _encrypted_content_warning(
            session_info["encryptedContentCounts"],
            current.provider or DEFAULT_PROVIDER,
        ),
        "sqliteCounts": sqlite_counts,
        "backupRoot": str(default_backup_root(normalized_home)),
        "backupSummary": get_backup_summary(normalized_home),
    }


def run_sync(
    codex_home: str | Path | None = None,
    provider: str | None = None,
    config_backup_text: str | None = None,
    keep_count: int = DEFAULT_BACKUP_RETENTION_COUNT,
) -> dict[str, Any]:
    if keep_count < 1:
        raise ValueError("keep_count must be 1 or greater")
    normalized_home = _normalize_codex_home(codex_home)
    _ensure_codex_home(normalized_home)
    config_path = normalized_home / "config.toml"
    config_text = read_config_text(config_path)
    current = read_current_provider_from_text(config_text)
    target_provider = provider or current.provider or DEFAULT_PROVIDER
    session_info = collect_session_changes(normalized_home, target_provider)
    changes = session_info["changes"]
    assert_sqlite_writable(normalized_home)
    backup_dir = create_backup(normalized_home, target_provider, changes, config_path, config_backup_text)
    applied_changes = []
    try:
        apply_result = apply_session_changes(changes)
        applied_set = set(apply_result["appliedPaths"])
        applied_changes = [change for change in changes if str(change.path) in applied_set]
        update_session_backup_manifest(backup_dir, applied_changes)
        sqlite_result = update_sqlite_provider(
            normalized_home,
            target_provider,
            session_info["userEventThreadIds"],
            session_info["threadCwdById"],
        )
    except Exception:
        if applied_changes:
            update_session_backup_manifest(backup_dir, applied_changes)
            restore_backup(backup_dir, normalized_home, restore_config=False, restore_database=False)
        raise
    prune_result = prune_backups(normalized_home, keep_count)
    return {
        "codexHome": str(normalized_home),
        "targetProvider": target_provider,
        "previousProvider": current.provider,
        "backupDir": str(backup_dir),
        "changedSessionFiles": apply_result["appliedChanges"],
        "skippedLockedRolloutFiles": apply_result["skippedPaths"],
        "sqliteRowsUpdated": sqlite_result["updatedRows"],
        "sqliteProviderRowsUpdated": sqlite_result["providerRowsUpdated"],
        "sqliteUserEventRowsUpdated": sqlite_result["userEventRowsUpdated"],
        "sqliteCwdRowsUpdated": sqlite_result["cwdRowsUpdated"],
        "sqlitePresent": sqlite_result["databasePresent"],
        "rolloutCountsBefore": session_info["providerCounts"],
        "encryptedContentCounts": session_info["encryptedContentCounts"],
        "encryptedContentWarning": _encrypted_content_warning(session_info["encryptedContentCounts"], target_provider),
        "autoPruneResult": prune_result,
        "autoPruneWarning": None,
    }


def run_switch(
    codex_home: str | Path | None,
    provider: str,
    keep_count: int = DEFAULT_BACKUP_RETENTION_COUNT,
) -> dict[str, Any]:
    if not provider:
        raise ValueError("Missing provider id")
    normalized_home = _normalize_codex_home(codex_home)
    _ensure_codex_home(normalized_home)
    config_path = normalized_home / "config.toml"
    original_config = read_config_text(config_path)
    if not config_declares_provider(original_config, provider):
        providers = ", ".join(list_configured_provider_ids(original_config))
        raise ValueError(f'Provider "{provider}" is not available in config.toml. Use one of: {providers}')
    write_config_text(config_path, set_root_provider_in_text(original_config, provider))
    try:
        result = run_sync(normalized_home, provider, original_config, keep_count)
    except Exception:
        write_config_text(config_path, original_config)
        raise
    result["configUpdated"] = True
    return result


def run_restore(
    codex_home: str | Path | None,
    backup_dir: str | Path,
    restore_config: bool = True,
    restore_database: bool = True,
    restore_sessions: bool = True,
) -> dict[str, Any]:
    normalized_home = _normalize_codex_home(codex_home)
    _ensure_codex_home(normalized_home)
    return restore_backup(
        Path(backup_dir).expanduser().resolve(),
        normalized_home,
        restore_config,
        restore_database,
        restore_sessions,
    )


def run_prune_backups(codex_home: str | Path | None, keep_count: int) -> dict[str, Any]:
    normalized_home = _normalize_codex_home(codex_home)
    _ensure_codex_home(normalized_home)
    return prune_backups(normalized_home, keep_count)
