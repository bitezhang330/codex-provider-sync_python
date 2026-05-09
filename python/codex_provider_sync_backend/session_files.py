from __future__ import annotations

import errno
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .constants import SESSION_DIRS

LOCK_ERRNOS = {errno.EACCES, errno.EPERM, errno.EBUSY}
LOCK_WINERRORS = {5, 32, 33}


@dataclass(frozen=True)
class SessionChange:
    path: Path
    directory: str
    thread_id: str | None
    original_first_line: str
    original_separator: str
    original_provider: str
    updated_first_line: str
    original_mtime_ns: int


def _empty_counts() -> dict[str, dict[str, int]]:
    return {"sessions": {}, "archived_sessions": {}}


def _increment(counts: dict[str, dict[str, int]], scope: str, provider: str) -> None:
    counts[scope][provider] = counts[scope].get(provider, 0) + 1


def _rollout_files(root_dir: Path) -> list[Path]:
    if not root_dir.exists():
        return []
    return sorted(
        file_path
        for file_path in root_dir.rglob("rollout-*.jsonl")
        if file_path.is_file()
    )


def _read_first_line(file_path: Path) -> tuple[str, str]:
    with file_path.open("rb") as handle:
        raw = handle.readline()
    if raw.endswith(b"\r\n"):
        return raw[:-2].decode("utf-8"), "\r\n"
    if raw.endswith(b"\n"):
        return raw[:-1].decode("utf-8"), "\n"
    return raw.decode("utf-8"), ""


def _parse_meta(first_line: str) -> dict[str, Any] | None:
    try:
        parsed = json.loads(first_line)
    except json.JSONDecodeError:
        return None
    if parsed.get("type") != "session_meta" or not isinstance(parsed.get("payload"), dict):
        return None
    return parsed


def _record_has_user_event(record: Any) -> bool:
    if not isinstance(record, dict):
        return False
    if record.get("type") == "event_msg" and record.get("payload", {}).get("type") == "user_message":
        return True
    for key in ("payload", "item", "msg"):
        value = record.get(key)
        if isinstance(value, dict) and value.get("type") == "message" and value.get("role") == "user":
            return True
    return False


def _scan_tail(file_path: Path) -> tuple[bool, bool]:
    has_encrypted = False
    has_user_event = False
    with file_path.open("r", encoding="utf-8") as handle:
        for index, line in enumerate(handle):
            if "encrypted_content" in line:
                has_encrypted = True
            if index == 0 or has_user_event:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if _record_has_user_event(record):
                has_user_event = True
    return has_encrypted, has_user_event


def _to_desktop_workspace_path(value: Any) -> Any:
    if not isinstance(value, str) or not value.strip():
        return value
    trimmed = value.strip()
    if trimmed.startswith("\\\\?\\UNC\\"):
        return f"\\\\{trimmed[8:]}".replace("/", "\\")
    if trimmed.startswith("\\\\?\\"):
        return trimmed[4:].replace("/", "\\")
    return value


def _is_locked_file_error(error: OSError) -> bool:
    winerror = getattr(error, "winerror", None)
    return isinstance(error, PermissionError) or error.errno in LOCK_ERRNOS or winerror in LOCK_WINERRORS


def session_change_to_manifest_entry(change: SessionChange) -> dict[str, Any]:
    return {
        "path": str(change.path),
        "originalFirstLine": change.original_first_line,
        "originalSeparator": change.original_separator,
        "originalMtimeNs": change.original_mtime_ns,
    }


def collect_session_changes(codex_home: Path, target_provider: str) -> dict[str, Any]:
    changes: list[SessionChange] = []
    provider_counts = _empty_counts()
    encrypted_counts = _empty_counts()
    user_event_thread_ids: set[str] = set()
    thread_cwd_by_id: dict[str, str] = {}

    for directory in SESSION_DIRS:
        for rollout_path in _rollout_files(codex_home / directory):
            first_line, separator = _read_first_line(rollout_path)
            parsed = _parse_meta(first_line)
            if parsed is None:
                continue
            payload = parsed["payload"]
            provider = payload.get("model_provider") or "(missing)"
            thread_id = payload.get("id") if isinstance(payload.get("id"), str) else None
            _increment(provider_counts, directory, provider)
            if thread_id and isinstance(payload.get("cwd"), str) and payload["cwd"].strip():
                thread_cwd_by_id[thread_id] = _to_desktop_workspace_path(payload["cwd"])
            has_encrypted, has_user_event = _scan_tail(rollout_path)
            if has_encrypted:
                _increment(encrypted_counts, directory, provider)
            if thread_id and has_user_event:
                user_event_thread_ids.add(thread_id)
            if target_provider == "__status_only__" or provider == target_provider:
                continue
            stat = rollout_path.stat()
            next_record = dict(parsed)
            next_payload = dict(payload)
            next_payload["model_provider"] = target_provider
            next_record["payload"] = next_payload
            changes.append(
                SessionChange(
                    path=rollout_path,
                    directory=directory,
                    thread_id=thread_id,
                    original_first_line=first_line,
                    original_separator=separator,
                    original_provider=provider,
                    updated_first_line=json.dumps(next_record, separators=(",", ":")),
                    original_mtime_ns=stat.st_mtime_ns,
                )
            )

    return {
        "changes": changes,
        "lockedPaths": [],
        "providerCounts": provider_counts,
        "encryptedContentCounts": encrypted_counts,
        "userEventThreadIds": user_event_thread_ids,
        "threadCwdById": thread_cwd_by_id,
    }


def _apply_session_change(change: SessionChange) -> bool:
    first_line, separator = _read_first_line(change.path)
    if first_line != change.original_first_line or separator != change.original_separator:
        return False
    with change.path.open("r", encoding="utf-8", newline="") as handle:
        _ = handle.readline()
        tail = handle.read()
    change.path.write_text(
        f"{change.updated_first_line}{change.original_separator}{tail}",
        encoding="utf-8",
        newline="",
    )
    os.utime(change.path, ns=(change.path.stat().st_atime_ns, change.original_mtime_ns))
    return True


def _restore_applied_changes(applied_changes: list[SessionChange]) -> None:
    if not applied_changes:
        return
    restore_session_changes([session_change_to_manifest_entry(change) for change in applied_changes])


def apply_session_changes(changes: list[SessionChange]) -> dict[str, Any]:
    applied_changes: list[SessionChange] = []
    skipped_paths: list[str] = []
    for change in changes:
        try:
            applied = _apply_session_change(change)
        except OSError as error:
            if _is_locked_file_error(error):
                skipped_paths.append(str(change.path))
                continue
            _restore_applied_changes(applied_changes)
            raise
        except Exception:
            _restore_applied_changes(applied_changes)
            raise
        if applied:
            applied_changes.append(change)
        else:
            skipped_paths.append(str(change.path))
    applied_paths = [str(change.path) for change in applied_changes]
    return {
        "appliedChanges": len(applied_paths),
        "appliedPaths": sorted(applied_paths),
        "skippedPaths": sorted(skipped_paths),
    }


def restore_session_changes(manifest_entries: list[dict[str, Any]]) -> None:
    for entry in manifest_entries:
        file_path = Path(entry["path"])
        with file_path.open("r", encoding="utf-8", newline="") as handle:
            _ = handle.readline()
            tail = handle.read()
        separator = entry.get("originalSeparator") or "\n"
        file_path.write_text(f"{entry['originalFirstLine']}{separator}{tail}", encoding="utf-8", newline="")
        mtime_ns = entry.get("originalMtimeNs")
        if isinstance(mtime_ns, int):
            os.utime(file_path, ns=(file_path.stat().st_atime_ns, mtime_ns))
