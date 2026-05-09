import { invoke } from "@tauri-apps/api/core";
import {
  ArchiveRestore,
  FolderOpen,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react";
import { useEffect, useState } from "react";

type ProviderCounts = Record<string, number>;

type StatusSnapshot = {
  codexHome: string;
  currentProvider: string;
  currentProviderImplicit: boolean;
  configuredProviders: string[];
  rolloutCounts: {
    sessions: ProviderCounts;
    archived_sessions: ProviderCounts;
  };
  sqliteCounts: {
    sessions: ProviderCounts;
    archived_sessions: ProviderCounts;
    unreadable?: boolean;
    error?: string;
  } | null;
  backupRoot: string;
  backupSummary: {
    count: number;
    totalBytes: number;
  };
  encryptedContentWarning?: string | null;
};

type OperationResult = Record<string, unknown>;

const DEFAULT_HOME = "";
const DEFAULT_BACKUP_RETENTION_COUNT = 5;

function formatCounts(counts?: ProviderCounts): string {
  const entries = Object.entries(counts ?? {});
  if (entries.length === 0) {
    return "none";
  }
  return entries.map(([provider, count]) => `${provider}: ${count}`).join(", ");
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  const units = ["KB", "MB", "GB", "TB"];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(value >= 10 ? 1 : 2).replace(/\.0$/, "")} ${units[unit]}`;
}

function resultSummary(result: OperationResult): string {
  return JSON.stringify(result, null, 2);
}

export function App() {
  const [codexHome, setCodexHome] = useState(DEFAULT_HOME);
  const [selectedProvider, setSelectedProvider] = useState("");
  const [backupDir, setBackupDir] = useState("");
  const [keepCount, setKeepCount] = useState(DEFAULT_BACKUP_RETENTION_COUNT);
  const [updateConfig, setUpdateConfig] = useState(false);
  const [restoreConfig, setRestoreConfig] = useState(false);
  const [restoreDatabase, setRestoreDatabase] = useState(true);
  const [restoreSessions, setRestoreSessions] = useState(true);
  const [status, setStatus] = useState<StatusSnapshot | null>(null);
  const [busy, setBusy] = useState(false);
  const [log, setLog] = useState("等待刷新状态");

  async function callBackend<T>(command: string, args: Record<string, unknown>): Promise<T> {
    setBusy(true);
    try {
      return await invoke<T>("backend_command", { command, args });
    } finally {
      setBusy(false);
    }
  }

  async function refresh() {
    try {
      const next = await callBackend<StatusSnapshot>("status", { codexHome: codexHome || null });
      setStatus(next);
      setCodexHome(next.codexHome);
      setSelectedProvider((current) => current || next.currentProvider);
      setLog(`已刷新 ${next.codexHome}`);
    } catch (error) {
      setLog(String(error));
    }
  }

  async function executeSync() {
    try {
      const command = updateConfig ? "switch" : "sync";
      const result = await callBackend<OperationResult>(command, {
        codexHome,
        provider: selectedProvider,
        keep: keepCount,
      });
      setLog(resultSummary(result));
      await refresh();
    } catch (error) {
      setLog(String(error));
    }
  }

  async function restore() {
    try {
      const result = await callBackend<OperationResult>("restore", {
        codexHome,
        backupDir,
        restoreConfig,
        restoreDatabase,
        restoreSessions,
      });
      setLog(resultSummary(result));
      await refresh();
    } catch (error) {
      setLog(String(error));
    }
  }

  async function prune() {
    try {
      const result = await callBackend<OperationResult>("prune-backups", {
        codexHome,
        keep: keepCount,
      });
      setLog(resultSummary(result));
      await refresh();
    } catch (error) {
      setLog(String(error));
    }
  }

  useEffect(() => {
    void refresh();
  }, []);

  const providers = status?.configuredProviders ?? [];

  return (
    <main className="app-shell">
      <section className="topbar">
        <div>
          <p className="eyebrow">Codex Provider Sync</p>
          <h1>Provider 会话可见性修复</h1>
        </div>
        <button className="icon-button primary" onClick={refresh} disabled={busy} title="刷新">
          <RefreshCw size={18} />
          Refresh
        </button>
      </section>

      <section className="workspace-band">
        <label className="field wide">
          <span>Codex Home</span>
          <input
            value={codexHome}
            onChange={(event) => setCodexHome(event.target.value)}
            placeholder="默认使用 ~/.codex"
          />
        </label>
        <label className="field">
          <span>保留备份数</span>
          <input
            type="number"
            min={1}
            max={100000}
            value={keepCount}
            onChange={(event) => setKeepCount(Number(event.target.value))}
          />
        </label>
      </section>

      <section className="content-grid">
        <section className="panel">
          <div className="panel-title">
            <ShieldCheck size={18} />
            当前状态
          </div>
          <dl className="status-list">
            <dt>当前 Provider</dt>
            <dd>{status ? `${status.currentProvider}${status.currentProviderImplicit ? " (implicit)" : ""}` : "-"}</dd>
            <dt>Rollout</dt>
            <dd>sessions: {formatCounts(status?.rolloutCounts.sessions)}</dd>
            <dt>Archived</dt>
            <dd>{formatCounts(status?.rolloutCounts.archived_sessions)}</dd>
            <dt>SQLite</dt>
            <dd>
              {status?.sqliteCounts?.unreadable
                ? status.sqliteCounts.error
                : `sessions: ${formatCounts(status?.sqliteCounts?.sessions)}`}
            </dd>
            <dt>Backups</dt>
            <dd>
              {status ? `${status.backupSummary.count} (${formatBytes(status.backupSummary.totalBytes)})` : "-"}
            </dd>
          </dl>
          {status?.encryptedContentWarning ? (
            <p className="warning">{status.encryptedContentWarning}</p>
          ) : null}
        </section>

        <section className="panel action-panel">
          <div className="panel-title">
            <Sparkles size={18} />
            执行
          </div>
          <label className="field">
            <span>目标 Provider</span>
            <select value={selectedProvider} onChange={(event) => setSelectedProvider(event.target.value)}>
              {providers.map((provider) => (
                <option key={provider} value={provider}>
                  {provider}
                </option>
              ))}
            </select>
          </label>
          <label className="check-row">
            <input
              type="checkbox"
              checked={updateConfig}
              onChange={(event) => setUpdateConfig(event.target.checked)}
            />
            同时改写 config.toml
          </label>
          <button className="command-button" onClick={executeSync} disabled={busy || !selectedProvider}>
            <RotateCcw size={18} />
            Execute
          </button>
          <div className="restore-box">
            <label className="field">
              <span>Backup Directory</span>
              <input value={backupDir} onChange={(event) => setBackupDir(event.target.value)} />
            </label>
            <div className="restore-options">
              <label className="check-row">
                <input
                  type="checkbox"
                  checked={restoreConfig}
                  onChange={(event) => setRestoreConfig(event.target.checked)}
                />
                恢复 config.toml
              </label>
              <label className="check-row">
                <input
                  type="checkbox"
                  checked={restoreDatabase}
                  onChange={(event) => setRestoreDatabase(event.target.checked)}
                />
                恢复 SQLite
              </label>
              <label className="check-row">
                <input
                  type="checkbox"
                  checked={restoreSessions}
                  onChange={(event) => setRestoreSessions(event.target.checked)}
                />
                恢复 rollout metadata
              </label>
            </div>
            <button className="ghost-button" onClick={restore} disabled={busy || !backupDir}>
              <ArchiveRestore size={18} />
              Restore Backup
            </button>
          </div>
          <button className="ghost-button" onClick={prune} disabled={busy}>
            <Trash2 size={18} />
            Clean Old Backups
          </button>
        </section>

        <section className="panel log-panel">
          <div className="panel-title">
            <FolderOpen size={18} />
            执行日志
          </div>
          <pre>{log}</pre>
        </section>
      </section>
    </main>
  );
}
