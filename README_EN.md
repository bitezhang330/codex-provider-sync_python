<div align="center">

# codex-provider-sync_python

### Python backend + Tauri 2 + React UI for Codex provider metadata sync

[![Platform](https://img.shields.io/badge/platform-Windows-lightgrey.svg)](https://github.com/bitezhang330/codex-provider-sync_python)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Tauri](https://img.shields.io/badge/Tauri-2.x-24c8db.svg)](https://tauri.app/)
[![Node](https://img.shields.io/badge/node-24%2B-brightgreen.svg)](https://nodejs.org/)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

English | [中文](README.md)

</div>

## What This Fork Does

This is a Python/Tauri rewrite branch of `Dailin521/codex-provider-sync`.

The goal is unchanged: after switching Codex `model_provider`, make old Codex sessions visible again in Codex Desktop or `/resume`.

This fork adds:

- `python/`: Python backend for `status`, `sync`, `switch`, `restore`, and `prune-backups`.
- `frontend/`: React + Vite desktop UI.
- `src-tauri/`: Tauri 2 / Rust desktop shell and sidecar bridge.
- `scripts/publish-tauri-windows.ps1`: Windows packaging script for NSIS and portable EXE output.

Legacy implementations are kept for compatibility:

- `src/`: original Node CLI.
- `desktop/`: original WinForms GUI.

## Problem It Solves

After switching providers, Codex sessions may still exist on disk but become invisible because provider metadata is no longer aligned across:

- rollout files under `~/.codex/sessions` and `~/.codex/archived_sessions`
- SQLite metadata in `~/.codex/state_5.sqlite`
- project visibility metadata

This tool syncs that metadata so old sessions are associated with the current provider again.

## Windows Desktop App

Development:

```powershell
npm install
npm run tauri:dev
```

Windows packaging:

```powershell
powershell -ExecutionPolicy Bypass -File ./scripts/publish-tauri-windows.ps1
```

Artifacts are copied to:

```text
artifacts/tauri-windows/
```

The publish script:

- installs frontend dependencies
- builds the React UI
- packages the Python backend sidecar with PyInstaller
- runs the Tauri NSIS build
- copies the portable EXE to `artifacts/tauri-windows`

Default Python path:

```text
C:/ProgramData/anaconda3/envs/obj/python.exe
```

Override it with:

```powershell
powershell -ExecutionPolicy Bypass -File ./scripts/publish-tauri-windows.ps1 -Python C:/path/to/python.exe
```

## Python Backend

Run tests:

```powershell
C:/ProgramData/anaconda3/envs/obj/python.exe -m pytest python/tests -q
```

Call the backend CLI directly:

```powershell
$env:PYTHONPATH = "python"
C:/ProgramData/anaconda3/envs/obj/python.exe -m codex_provider_sync_backend.cli status
C:/ProgramData/anaconda3/envs/obj/python.exe -m codex_provider_sync_backend.cli sync
```

Common commands:

```bash
status
sync
sync --provider openai
switch apigather
restore C:\Users\you\.codex\backups_state\provider-sync\<timestamp>
prune-backups --keep 5
```

Defaults match the original implementation:

- `sync --keep` and `switch --keep` require at least `1`; default retention is `5`.
- `prune-backups --keep` allows `0`.
- `restore` restores SQLite and rollout metadata by default; the UI does not restore `config.toml` by default to avoid changing the current provider config unexpectedly.

## Legacy Node CLI

The original CLI is still available:

```bash
npm test
node ./src/cli.js status
node ./src/cli.js sync
node ./src/cli.js switch openai
```

Install from this fork:

```bash
npm install -g git+https://github.com/bitezhang330/codex-provider-sync_python.git
codex-provider sync
```

## Verification

Recommended checks before committing:

```powershell
C:/ProgramData/anaconda3/envs/obj/python.exe -m pytest python/tests -q
npm test
npm run tauri:ui:build
cargo check --manifest-path src-tauri/Cargo.toml
```

Full Windows packaging check:

```powershell
powershell -ExecutionPolicy Bypass -File ./scripts/publish-tauri-windows.ps1
```

## Safety Boundaries

This tool only syncs metadata related to Codex session visibility.

- It does not manage login, authentication, `auth.json`, or third-party provider switchers.
- It does not rewrite message history, titles, or conversation content.
- It cannot re-encrypt old `encrypted_content` for another provider/account.
- Across providers/accounts, encrypted sessions may become visible again, but continuing or compacting them can still fail with `invalid_encrypted_content`.
- Each `sync` / `switch` creates a backup first and keeps the latest 5 managed backups by default.

Backup path:

```text
~/.codex/backups_state/provider-sync/<timestamp>
```

## Troubleshooting

If `state_5.sqlite is currently in use`:

- Close Codex, Codex App, and app-server, then retry.

If rollout files are locked:

- The tool skips locked files and continues with other historical sessions.
- Run `sync` again after the active session ends.

If Codex Desktop still does not show some project sessions:

- Codex Desktop may only load the first 50 recent sessions on the initial page.
- This tool does not modify `updated_at` or file times to force old sessions into that list.

## Related Docs

- Chinese README: [README.md](README.md)
- GUI notes: [README_GUI_ZH.md](README_GUI_ZH.md)
- Agent guide: [AGENTS.md](AGENTS.md)

## License

MIT
