from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .constants import DEFAULT_PROVIDER


@dataclass(frozen=True)
class CurrentProvider:
    provider: str
    implicit: bool


def _split_lines(text: str) -> list[str]:
    return re.split(r"\r?\n", text)


def _escape_toml_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def read_config_text(config_path: Path) -> str:
    return config_path.read_text(encoding="utf-8")


def write_config_text(config_path: Path, config_text: str) -> None:
    config_path.write_text(config_text, encoding="utf-8")


def read_current_provider_from_text(config_text: str) -> CurrentProvider:
    for line in _split_lines(config_text):
        trimmed = line.strip()
        if not trimmed or trimmed.startswith("#"):
            continue
        if trimmed.startswith("["):
            break
        match = re.match(r'^model_provider\s*=\s*"([^"]+)"\s*$', trimmed)
        if match:
            return CurrentProvider(match.group(1), False)
    return CurrentProvider(DEFAULT_PROVIDER, True)


def list_configured_provider_ids(config_text: str) -> list[str]:
    provider_ids = {DEFAULT_PROVIDER}
    for match in re.finditer(r"^\[model_providers\.([A-Za-z0-9_.-]+)]\s*$", config_text, re.MULTILINE):
        provider_ids.add(match.group(1))
    return sorted(provider_ids)


def config_declares_provider(config_text: str, provider: str) -> bool:
    return provider in list_configured_provider_ids(config_text)


def set_root_provider_in_text(config_text: str, provider: str) -> str:
    lines = _split_lines(config_text)
    insert_index = len(lines)
    had_trailing_newline = config_text.endswith("\n")

    for index, line in enumerate(lines):
        trimmed = line.strip()
        if not trimmed or trimmed.startswith("#"):
            insert_index = index + 1
            continue
        if trimmed.startswith("["):
            insert_index = index
            break
        if re.match(r"^model_provider\s*=", trimmed):
            lines[index] = f'model_provider = "{_escape_toml_string(provider)}"'
            next_text = "\n".join(lines)
            return next_text if had_trailing_newline else next_text.rstrip("\n")
        insert_index = index + 1

    lines.insert(insert_index, f'model_provider = "{_escape_toml_string(provider)}"')
    next_text = "\n".join(lines)
    return f"{next_text}\n" if had_trailing_newline else next_text
