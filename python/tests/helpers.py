from __future__ import annotations

import json
import sqlite3
from pathlib import Path


def make_codex_home(tmp_path: Path) -> Path:
    codex_home = tmp_path / ".codex"
    (codex_home / "sessions" / "2026" / "03" / "19").mkdir(parents=True)
    (codex_home / "archived_sessions" / "2026" / "03" / "18").mkdir(parents=True)
    return codex_home


def write_config(codex_home: Path, model_provider_line: str = "") -> None:
    prefix = f"{model_provider_line}\n" if model_provider_line else ""
    text = (
        f"{prefix}sandbox_mode = \"danger-full-access\"\n\n"
        "[model_providers.apigather]\n"
        "base_url = \"https://example.com\"\n"
    )
    (codex_home / "config.toml").write_text(text, encoding="utf-8")


def write_rollout(file_path: Path, thread_id: str, provider: str) -> None:
    payload = {
        "id": thread_id,
        "timestamp": "2026-03-19T00:00:00.000Z",
        "cwd": "C:\\AITemp",
        "source": "cli",
        "cli_version": "0.115.0",
        "model_provider": provider,
    }
    records = [
        {"timestamp": payload["timestamp"], "type": "session_meta", "payload": payload},
        {
            "timestamp": payload["timestamp"],
            "type": "event_msg",
            "payload": {"type": "user_message", "message": "hi"},
        },
    ]
    lines = [json.dumps(record, separators=(",", ":")) for record in records]
    file_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_state_db(codex_home: Path, rows: list[dict[str, object]]) -> None:
    db_path = codex_home / "state_5.sqlite"
    with sqlite3.connect(db_path) as connection:
        connection.execute(
            """
            CREATE TABLE threads (
              id TEXT PRIMARY KEY,
              model_provider TEXT,
              cwd TEXT NOT NULL DEFAULT '',
              archived INTEGER NOT NULL DEFAULT 0,
              first_user_message TEXT NOT NULL DEFAULT ''
            )
            """
        )
        for row in rows:
            connection.execute(
                """
                INSERT INTO threads (id, model_provider, cwd, archived, first_user_message)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    row["id"],
                    row["model_provider"],
                    row.get("cwd", "C:\\AITemp"),
                    1 if row.get("archived") else 0,
                    row.get("first_user_message", "hello"),
                ),
            )


def read_sqlite_providers(codex_home: Path) -> list[tuple[str, str]]:
    with sqlite3.connect(codex_home / "state_5.sqlite") as connection:
        return connection.execute(
            "SELECT id, model_provider FROM threads ORDER BY id"
        ).fetchall()
