from __future__ import annotations

import os
from pathlib import Path

DEFAULT_PROVIDER = "openai"
DEFAULT_BACKUP_RETENTION_COUNT = 5
SESSION_DIRS = ("sessions", "archived_sessions")
DB_FILE_BASENAME = "state_5.sqlite"


def default_codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").resolve()


def default_backup_root(codex_home: Path) -> Path:
    return codex_home / "backups_state" / "provider-sync"
