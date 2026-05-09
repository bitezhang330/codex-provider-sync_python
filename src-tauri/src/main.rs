use serde::Serialize;
use serde_json::Value;
use std::env;
use std::path::{Path, PathBuf};
use std::process::Command;
use tauri_plugin_shell::ShellExt;

#[derive(Debug, thiserror::Error)]
enum BackendError {
    #[error("failed to locate Python backend")]
    MissingBackend,
    #[error("backend process failed: {0}")]
    Process(String),
    #[error("backend returned invalid JSON: {0}")]
    InvalidJson(String),
}

impl Serialize for BackendError {
    fn serialize<S>(&self, serializer: S) -> Result<S::Ok, S::Error>
    where
        S: serde::Serializer,
    {
        serializer.serialize_str(&self.to_string())
    }
}

fn repo_python_module_path() -> Option<PathBuf> {
    let manifest_dir = Path::new(env!("CARGO_MANIFEST_DIR"));
    let repo_root = manifest_dir.parent()?;
    let python_root = repo_root.join("python");
    python_root.exists().then_some(python_root)
}

fn backend_program() -> Result<(PathBuf, Vec<String>), BackendError> {
    let python = env::var("CODEX_PROVIDER_SYNC_PYTHON")
        .unwrap_or_else(|_| "C:/ProgramData/anaconda3/envs/obj/python.exe".to_string());
    let python_path = PathBuf::from(python);
    if !python_path.exists() {
        return Err(BackendError::MissingBackend);
    }

    let mut args = Vec::new();
    args.push("-m".to_string());
    args.push("codex_provider_sync_backend.cli".to_string());
    Ok((python_path, args))
}

fn push_common_args(args: &mut Vec<String>, payload: &Value) {
    if let Some(codex_home) = payload.get("codexHome").and_then(Value::as_str) {
        if !codex_home.trim().is_empty() {
            args.push("--codex-home".to_string());
            args.push(codex_home.to_string());
        }
    }
}

fn command_args(command: &str, payload: Value) -> Result<Vec<String>, BackendError> {
    let mut args = Vec::new();
    match command {
        "status" => {
            args.push("status".to_string());
            push_common_args(&mut args, &payload);
        }
        "sync" => {
            args.push("sync".to_string());
            push_common_args(&mut args, &payload);
            if let Some(provider) = payload.get("provider").and_then(Value::as_str) {
                if !provider.trim().is_empty() {
                    args.push("--provider".to_string());
                    args.push(provider.to_string());
                }
            }
            if let Some(keep) = payload.get("keep").and_then(Value::as_i64) {
                args.push("--keep".to_string());
                args.push(keep.to_string());
            }
        }
        "switch" => {
            args.push("switch".to_string());
            let provider = payload
                .get("provider")
                .and_then(Value::as_str)
                .ok_or_else(|| BackendError::Process("missing provider".to_string()))?;
            args.push(provider.to_string());
            push_common_args(&mut args, &payload);
            if let Some(keep) = payload.get("keep").and_then(Value::as_i64) {
                args.push("--keep".to_string());
                args.push(keep.to_string());
            }
        }
        "restore" => {
            args.push("restore".to_string());
            let backup_dir = payload
                .get("backupDir")
                .and_then(Value::as_str)
                .ok_or_else(|| BackendError::Process("missing backupDir".to_string()))?;
            args.push(backup_dir.to_string());
            push_common_args(&mut args, &payload);
            if payload.get("restoreConfig").and_then(Value::as_bool) == Some(false) {
                args.push("--no-config".to_string());
            }
            if payload.get("restoreDatabase").and_then(Value::as_bool) == Some(false) {
                args.push("--no-db".to_string());
            }
            if payload.get("restoreSessions").and_then(Value::as_bool) == Some(false) {
                args.push("--no-sessions".to_string());
            }
        }
        "prune-backups" => {
            args.push("prune-backups".to_string());
            push_common_args(&mut args, &payload);
            if let Some(keep) = payload.get("keep").and_then(Value::as_i64) {
                args.push("--keep".to_string());
                args.push(keep.to_string());
            }
        }
        _ => return Err(BackendError::Process(format!("unknown command: {command}"))),
    }
    Ok(args)
}

#[tauri::command]
async fn backend_command(app: tauri::AppHandle, command: String, args: Value) -> Result<Value, BackendError> {
    let command_args = command_args(&command, args)?;
    if let Ok(sidecar_command) = app.shell().sidecar("codex-provider-backend") {
        match sidecar_command.args(command_args.clone()).output().await {
            Ok(output) if output.status.success() => {
                return serde_json::from_slice(&output.stdout)
                    .map_err(|error| BackendError::InvalidJson(error.to_string()));
            }
            Ok(output) => {
                let stderr = String::from_utf8_lossy(&output.stderr).trim().to_string();
                return Err(BackendError::Process(stderr));
            }
            Err(_) => {
                // Development builds can run before the sidecar is packaged.
            }
        }
    }

    let (program, mut base_args) = backend_program()?;
    base_args.extend(command_args);
    let mut process = Command::new(program);
    process.args(base_args);
    if let Some(module_path) = repo_python_module_path() {
        process.env("PYTHONPATH", module_path);
    }

    let output = process
        .output()
        .map_err(|error| BackendError::Process(error.to_string()))?;

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr).trim().to_string();
        return Err(BackendError::Process(stderr));
    }

    serde_json::from_slice(&output.stdout)
        .map_err(|error| BackendError::InvalidJson(error.to_string()))
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .invoke_handler(tauri::generate_handler![backend_command])
        .setup(|app| {
            let _ = app.handle();
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running Codex Provider Sync");
}
