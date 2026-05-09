from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from .constants import DB_FILE_BASENAME


def state_db_path(codex_home: Path) -> Path:
    return codex_home / DB_FILE_BASENAME


def _table_has_column(connection: sqlite3.Connection, table: str, column: str) -> bool:
    rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
    return any(row[1] == column for row in rows)


def read_sqlite_provider_counts(codex_home: Path) -> dict[str, Any] | None:
    db_path = state_db_path(codex_home)
    if not db_path.exists():
        return None
    try:
        with sqlite3.connect(db_path) as connection:
            rows = connection.execute(
                """
                SELECT
                  CASE
                    WHEN model_provider IS NULL OR model_provider = '' THEN '(missing)'
                    ELSE model_provider
                  END AS provider,
                  archived,
                  COUNT(*) AS count
                FROM threads
                GROUP BY provider, archived
                ORDER BY archived, provider
                """
            ).fetchall()
    except sqlite3.DatabaseError:
        return {
            "sessions": {},
            "archived_sessions": {},
            "unreadable": True,
            "error": "state_5.sqlite is malformed or unreadable",
        }
    result = {"sessions": {}, "archived_sessions": {}}
    for provider, archived, count in rows:
        bucket = result["archived_sessions"] if archived else result["sessions"]
        bucket[provider] = count
    return result


def assert_sqlite_writable(codex_home: Path) -> dict[str, bool]:
    db_path = state_db_path(codex_home)
    if not db_path.exists():
        return {"databasePresent": False}
    try:
        with sqlite3.connect(db_path, timeout=5) as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.rollback()
    except sqlite3.OperationalError as error:
        raise RuntimeError(
            "Unable to update session provider metadata because state_5.sqlite is currently in use. "
            "Close Codex and the Codex app, then retry."
        ) from error
    except sqlite3.DatabaseError as error:
        raise RuntimeError("state_5.sqlite is malformed or unreadable") from error
    return {"databasePresent": True}


def update_sqlite_provider(
    codex_home: Path,
    target_provider: str,
    user_event_thread_ids: set[str] | None = None,
    thread_cwd_by_id: dict[str, str] | None = None,
) -> dict[str, Any]:
    db_path = state_db_path(codex_home)
    if not db_path.exists():
        return {
            "updatedRows": 0,
            "providerRowsUpdated": 0,
            "userEventRowsUpdated": 0,
            "cwdRowsUpdated": 0,
            "databasePresent": False,
        }

    with sqlite3.connect(db_path, timeout=5) as connection:
        connection.execute("BEGIN IMMEDIATE")
        provider_result = connection.execute(
            """
            UPDATE threads
            SET model_provider = ?
            WHERE COALESCE(model_provider, '') <> ?
            """,
            (target_provider, target_provider),
        )
        provider_rows = provider_result.rowcount if provider_result.rowcount >= 0 else 0
        user_event_rows = 0
        if user_event_thread_ids and _table_has_column(connection, "threads", "has_user_event"):
            for thread_id in user_event_thread_ids:
                result = connection.execute(
                    """
                    UPDATE threads
                    SET has_user_event = 1
                    WHERE id = ? AND COALESCE(has_user_event, 0) <> 1
                    """,
                    (thread_id,),
                )
                user_event_rows += result.rowcount if result.rowcount >= 0 else 0
        cwd_rows = 0
        if thread_cwd_by_id and _table_has_column(connection, "threads", "cwd"):
            for thread_id, cwd in thread_cwd_by_id.items():
                result = connection.execute(
                    """
                    UPDATE threads
                    SET cwd = ?
                    WHERE id = ? AND COALESCE(cwd, '') <> ?
                    """,
                    (cwd, thread_id, cwd),
                )
                cwd_rows += result.rowcount if result.rowcount >= 0 else 0
        connection.commit()
    return {
        "updatedRows": provider_rows + user_event_rows + cwd_rows,
        "providerRowsUpdated": provider_rows,
        "userEventRowsUpdated": user_event_rows,
        "cwdRowsUpdated": cwd_rows,
        "databasePresent": True,
    }
