from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from codex_provider_sync_backend.backup import get_backup_summary, prune_backups
from codex_provider_sync_backend.config_file import (
    config_declares_provider,
    list_configured_provider_ids,
    read_current_provider_from_text,
    set_root_provider_in_text,
)
from codex_provider_sync_backend.service import get_status, run_restore, run_switch, run_sync
from codex_provider_sync_backend.session_files import apply_session_changes, collect_session_changes

from .helpers import (
    make_codex_home,
    read_sqlite_providers,
    write_config,
    write_rollout,
    write_state_db,
)


def test_config_helpers() -> None:
    config = """
# comment
sandbox_mode = "danger-full-access"

[model_providers.apigather]
base_url = "https://example.com"
"""

    current = read_current_provider_from_text(config)
    assert current.provider == "openai"
    assert current.implicit is True
    assert list_configured_provider_ids(config) == ["apigather", "openai"]
    assert config_declares_provider(config, "apigather") is True
    assert config_declares_provider(config, "missing") is False

    next_text = set_root_provider_in_text(config, "apigather")
    assert 'model_provider = "apigather"' in next_text
    assert next_text.index('model_provider = "apigather"') < next_text.index("[model_providers.apigather]")


def test_sync_rewrites_rollouts_and_sqlite_then_restore_reverts(tmp_path: Path) -> None:
    codex_home = make_codex_home(tmp_path)
    write_config(codex_home, 'model_provider = "openai"')
    session_path = codex_home / "sessions" / "2026" / "03" / "19" / "rollout-a.jsonl"
    archived_path = codex_home / "archived_sessions" / "2026" / "03" / "18" / "rollout-b.jsonl"
    write_rollout(session_path, "thread-a", "apigather")
    write_rollout(archived_path, "thread-b", "newapi")
    write_state_db(
        codex_home,
        [
            {"id": "thread-a", "model_provider": "apigather", "archived": False},
            {"id": "thread-b", "model_provider": "newapi", "archived": True},
        ],
    )

    result = run_sync(codex_home=codex_home)

    assert result["targetProvider"] == "openai"
    assert result["changedSessionFiles"] == 2
    assert result["sqliteRowsUpdated"] == 2
    assert result["skippedLockedRolloutFiles"] == []
    assert '"model_provider":"openai"' in session_path.read_text(encoding="utf-8")
    assert '"model_provider":"openai"' in archived_path.read_text(encoding="utf-8")
    assert read_sqlite_providers(codex_home) == [
        ("thread-a", "openai"),
        ("thread-b", "openai"),
    ]

    run_restore(codex_home=codex_home, backup_dir=Path(result["backupDir"]))

    assert '"model_provider":"apigather"' in session_path.read_text(encoding="utf-8")
    assert '"model_provider":"newapi"' in archived_path.read_text(encoding="utf-8")


def test_status_and_switch_report_provider_counts(tmp_path: Path) -> None:
    codex_home = make_codex_home(tmp_path)
    write_config(codex_home)
    session_path = codex_home / "sessions" / "2026" / "03" / "19" / "rollout-a.jsonl"
    write_rollout(session_path, "thread-a", "openai")
    write_state_db(codex_home, [{"id": "thread-a", "model_provider": "openai"}])

    status = get_status(codex_home=codex_home)
    assert status["currentProvider"] == "openai"
    assert status["currentProviderImplicit"] is True
    assert status["rolloutCounts"]["sessions"] == {"openai": 1}

    result = run_switch(codex_home=codex_home, provider="apigather")
    assert result["configUpdated"] is True
    assert 'model_provider = "apigather"' in (codex_home / "config.toml").read_text(encoding="utf-8")
    assert '"model_provider":"apigather"' in session_path.read_text(encoding="utf-8")


def test_backup_summary_and_prune(tmp_path: Path) -> None:
    codex_home = make_codex_home(tmp_path)
    backup_root = codex_home / "backups_state" / "provider-sync"
    old_backup = backup_root / "20260101T000000000Z"
    new_backup = backup_root / "20260102T000000000Z"
    old_backup.mkdir(parents=True)
    new_backup.mkdir(parents=True)
    for backup in [old_backup, new_backup]:
        (backup / "metadata.json").write_text(
            json.dumps({"namespace": "provider-sync"}), encoding="utf-8"
        )

    summary = get_backup_summary(codex_home)
    assert summary["count"] == 2

    result = prune_backups(codex_home, keep_count=1)
    assert result["deletedCount"] == 1
    assert result["remainingCount"] == 1
    assert not old_backup.exists()
    assert new_backup.exists()


def test_python_cli_keep_defaults_match_node_cli(tmp_path: Path) -> None:
    codex_home = make_codex_home(tmp_path)
    write_config(codex_home)

    sync_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "codex_provider_sync_backend.cli",
            "sync",
            "--codex-home",
            str(codex_home),
            "--keep",
            "0",
        ],
        cwd=Path(__file__).resolve().parents[1],
        text=True,
        capture_output=True,
        check=False,
    )
    assert sync_result.returncode != 0
    assert "greater than or equal to 1" in sync_result.stderr

    prune_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "codex_provider_sync_backend.cli",
            "prune-backups",
            "--codex-home",
            str(codex_home),
            "--keep",
            "0",
        ],
        cwd=Path(__file__).resolve().parents[1],
        text=True,
        capture_output=True,
        check=False,
    )
    assert prune_result.returncode == 0
    assert json.loads(prune_result.stdout)["remainingCount"] == 0


def test_apply_session_changes_restores_prior_files_after_unexpected_error(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from codex_provider_sync_backend import session_files

    codex_home = make_codex_home(tmp_path)
    first_path = codex_home / "sessions" / "2026" / "03" / "19" / "rollout-a.jsonl"
    second_path = codex_home / "sessions" / "2026" / "03" / "19" / "rollout-b.jsonl"
    write_rollout(first_path, "thread-a", "apigather")
    write_rollout(second_path, "thread-b", "newapi")
    changes = collect_session_changes(codex_home, "openai")["changes"]
    original_apply = session_files._apply_session_change
    calls = 0

    def flaky_apply(change):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("boom")
        return original_apply(change)

    monkeypatch.setattr(session_files, "_apply_session_change", flaky_apply)

    with pytest.raises(RuntimeError, match="boom"):
        apply_session_changes(changes)

    assert '"model_provider":"apigather"' in first_path.read_text(encoding="utf-8")
    assert '"model_provider":"newapi"' in second_path.read_text(encoding="utf-8")


def test_apply_session_changes_skips_locked_file(tmp_path: Path, monkeypatch) -> None:
    from codex_provider_sync_backend import session_files

    codex_home = make_codex_home(tmp_path)
    first_path = codex_home / "sessions" / "2026" / "03" / "19" / "rollout-a.jsonl"
    second_path = codex_home / "sessions" / "2026" / "03" / "19" / "rollout-b.jsonl"
    write_rollout(first_path, "thread-a", "apigather")
    write_rollout(second_path, "thread-b", "newapi")
    changes = collect_session_changes(codex_home, "openai")["changes"]
    original_apply = session_files._apply_session_change

    def locked_apply(change):
        if change.path == second_path:
            raise PermissionError("file is locked")
        return original_apply(change)

    monkeypatch.setattr(session_files, "_apply_session_change", locked_apply)

    result = apply_session_changes(changes)

    assert result["appliedChanges"] == 1
    assert result["skippedPaths"] == [str(second_path)]
    assert '"model_provider":"openai"' in first_path.read_text(encoding="utf-8")
    assert '"model_provider":"newapi"' in second_path.read_text(encoding="utf-8")
