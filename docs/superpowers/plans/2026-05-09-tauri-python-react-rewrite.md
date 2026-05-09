# Tauri Python React Rewrite Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a Python backend plus Tauri 2 and React desktop application while keeping the existing Node CLI compatible.

**Architecture:** The Python package owns the new backend API and mirrors the existing provider sync operations. Tauri 2 owns the Windows desktop shell, launches the Python sidecar through Rust commands, and React renders a compact desktop UI over those commands. Existing Node and .NET code remains in place during the migration.

**Tech Stack:** Python 3.10, pytest, React, Vite, TypeScript, Tauri 2, Rust, NSIS bundling, PyInstaller sidecar packaging script.

---

## Chunk 1: Python Backend Core

### Task 1: Test the backend behavior

**Files:**
- Create: `python/tests/test_backend.py`
- Create: `python/tests/helpers.py`

- [ ] **Step 1: Write failing tests for config parsing and provider listing**

Run: `C:/ProgramData/anaconda3/envs/obj/python.exe -m pytest python/tests/test_backend.py -q`
Expected: FAIL because the Python package does not exist yet.

- [ ] **Step 2: Write failing tests for rollout and SQLite sync**

Run: `C:/ProgramData/anaconda3/envs/obj/python.exe -m pytest python/tests/test_backend.py -q`
Expected: FAIL because sync functions are missing.

- [ ] **Step 3: Write failing tests for backup restore and pruning**

Run: `C:/ProgramData/anaconda3/envs/obj/python.exe -m pytest python/tests/test_backend.py -q`
Expected: FAIL because backup functions are missing.

### Task 2: Implement the Python package

**Files:**
- Create: `python/codex_provider_sync_backend/__init__.py`
- Create: `python/codex_provider_sync_backend/constants.py`
- Create: `python/codex_provider_sync_backend/config_file.py`
- Create: `python/codex_provider_sync_backend/session_files.py`
- Create: `python/codex_provider_sync_backend/sqlite_state.py`
- Create: `python/codex_provider_sync_backend/backup.py`
- Create: `python/codex_provider_sync_backend/service.py`
- Create: `python/codex_provider_sync_backend/cli.py`
- Create: `python/requirements-dev.txt`

- [ ] **Step 1: Implement config parsing**

Run: `C:/ProgramData/anaconda3/envs/obj/python.exe -m pytest python/tests/test_backend.py::test_config_helpers -q`
Expected: PASS.

- [ ] **Step 2: Implement rollout scanning and rewriting**

Run: `C:/ProgramData/anaconda3/envs/obj/python.exe -m pytest python/tests/test_backend.py::test_sync_rewrites_rollouts_and_sqlite -q`
Expected: PASS.

- [ ] **Step 3: Implement backup restore and pruning**

Run: `C:/ProgramData/anaconda3/envs/obj/python.exe -m pytest python/tests/test_backend.py -q`
Expected: PASS.

## Chunk 2: Tauri 2 + React Desktop Shell

### Task 3: Add the React app

**Files:**
- Modify: `package.json`
- Modify: `package-lock.json`
- Create: `frontend/index.html`
- Create: `frontend/src/main.tsx`
- Create: `frontend/src/App.tsx`
- Create: `frontend/src/styles.css`
- Create: `frontend/tsconfig.json`
- Create: `frontend/tsconfig.node.json`
- Create: `frontend/vite.config.ts`

- [ ] **Step 1: Add React and Vite dependencies**

Run: `npm install`
Expected: packages install without errors.

- [ ] **Step 2: Build a compact operational UI**

Run: `npm run tauri:ui:build`
Expected: Vite build succeeds.

### Task 4: Add the Tauri 2 shell

**Files:**
- Create: `src-tauri/Cargo.toml`
- Create: `src-tauri/build.rs`
- Create: `src-tauri/tauri.conf.json`
- Create: `src-tauri/src/main.rs`
- Create: `src-tauri/icons/icon.ico`

- [ ] **Step 1: Add Tauri Rust command bridge**

Run: `cargo check --manifest-path src-tauri/Cargo.toml`
Expected: Rust code compiles.

- [ ] **Step 2: Configure Windows bundles**

Run: `npm run tauri:build -- --bundles nsis`
Expected: NSIS build starts when required Windows tooling is present.

## Chunk 3: Packaging Scripts and Docs

### Task 5: Add packaging scripts

**Files:**
- Create: `scripts/build-python-sidecar.ps1`
- Create: `scripts/publish-tauri-windows.ps1`
- Modify: `.gitignore`
- Modify: `README_ZH.md`
- Modify: `README_GUI_ZH.md`

- [ ] **Step 1: Add PyInstaller sidecar build script**

Run: `powershell -ExecutionPolicy Bypass -File scripts/build-python-sidecar.ps1`
Expected: creates the backend sidecar executable under `src-tauri/binaries`.

- [ ] **Step 2: Add Windows publish script**

Run: `powershell -ExecutionPolicy Bypass -File scripts/publish-tauri-windows.ps1`
Expected: runs UI build, sidecar build, NSIS build, and copies portable output.

## Verification

- [ ] Run Python tests: `C:/ProgramData/anaconda3/envs/obj/python.exe -m pytest python/tests -q`
- [ ] Run existing Node tests: `npm test`
- [ ] Run React build: `npm run tauri:ui:build`
- [ ] Run Rust check: `cargo check --manifest-path src-tauri/Cargo.toml`
- [ ] Run package script enough to validate script syntax; full NSIS build may require Tauri bundler prerequisites.
