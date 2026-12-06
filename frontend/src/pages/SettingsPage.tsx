import React, { useCallback, useEffect, useState } from 'react';
import { Building2, KeyRound, Lock, Save, Shield, Trash2 } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import {
  ChartCard,
  ErrorBanner,
  LoadingState,
  StatusBadge,
  SuccessBanner,
} from '../components/ui/Primitives';
import type { User, UserRole } from '../types';

interface RuntimeSettings {
  database_dialect: string;
  storage_backend: 'local' | 's3';
  drift_share_threshold: number;
  psi_threshold: number;
  performance_drop_threshold: number;
  ollama: { available: boolean; model: string; base_url: string };
}

interface SessionItem {
  session_id: string;
  ip_address?: string | null;
  user_agent?: string | null;
  expires_at: string;
  revoked_at?: string | null;
  created_at: string;
  is_current: boolean;
}

interface ApiKeyItem {
  id: number;
  name: string;
  key_prefix: string;
  scopes_json: string[];
  expires_at?: string | null;
  revoked_at?: string | null;
  created_at: string;
  raw_key?: string | null;
}

interface WorkspaceItem {
  id: number;
  organization_id: number;
  name: string;
  slug: string;
  description?: string | null;
  is_default: boolean;
}

export const SettingsPage: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'admin';
  const canMintKey = (user?.role === 'admin' || user?.role === 'analyst') && !user?.is_demo;

  const [settings, setSettings] = useState<RuntimeSettings | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [apiKeys, setApiKeys] = useState<ApiKeyItem[]>([]);
  const [workspaces, setWorkspaces] = useState<WorkspaceItem[]>([]);

  const [driftThreshold, setDriftThreshold] = useState(0.3);
  const [psiThreshold, setPsiThreshold] = useState(0.2);
  const [perfThreshold, setPerfThreshold] = useState(0.05);
  const [ollamaUrl, setOllamaUrl] = useState('http://localhost:11434');
  const [ollamaModel, setOllamaModel] = useState('llama3.2:1b');
  const [etlInterval, setEtlInterval] = useState(0);
  const [monInterval, setMonInterval] = useState(0);

  const [newKeyName, setNewKeyName] = useState('');
  const [mintedKey, setMintedKey] = useState<string | null>(null);
  const [newWsName, setNewWsName] = useState('');
  const [curPw, setCurPw] = useState('');
  const [newPw, setNewPw] = useState('');

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [s, sessList, wsList] = await Promise.all([
        apiRequest<RuntimeSettings>('/settings'),
        apiRequest<SessionItem[]>('/auth/sessions').catch(() => []),
        apiRequest<WorkspaceItem[]>('/auth/workspaces').catch(() => []),
      ]);
      setSettings(s);
      setSessions(sessList);
      setWorkspaces(wsList);
      setDriftThreshold(s.drift_share_threshold);
      setPsiThreshold(s.psi_threshold);
      setPerfThreshold(s.performance_drop_threshold);
      setOllamaUrl(s.ollama.base_url);
      setOllamaModel(s.ollama.model);
      if (canMintKey) {
        setApiKeys(await apiRequest<ApiKeyItem[]>('/auth/api-keys').catch(() => []));
      }
      if (isAdmin) {
        setUsers(await apiRequest<User[]>('/auth/users'));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed loading settings.');
    } finally {
      setLoading(false);
    }
  }, [isAdmin, canMintKey]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSavedMsg(null);
    try {
      const updated = await apiRequest<RuntimeSettings>('/settings', {
        method: 'PATCH',
        body: JSON.stringify({
          drift_share_threshold: driftThreshold,
          psi_threshold: psiThreshold,
          performance_drop_threshold: perfThreshold,
          ollama_base_url: ollamaUrl,
          ollama_model: ollamaModel,
          scheduled_etl_interval_minutes: etlInterval,
          scheduled_monitoring_interval_minutes: monInterval,
        }),
      });
      setSettings(updated);
      setSavedMsg('Platform configuration updated.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed updating settings.');
    } finally {
      setSaving(false);
    }
  };

  const handleRoleChange = async (uid: number, role: UserRole) => {
    setError(null);
    try {
      await apiRequest(`/auth/users/${uid}/role`, {
        method: 'PATCH',
        body: JSON.stringify({ role }),
      });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Role update failed.');
    }
  };

  const handleMintKey = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newKeyName.trim()) return;
    setError(null);
    setMintedKey(null);
    try {
      const created = await apiRequest<ApiKeyItem>('/auth/api-keys', {
        method: 'POST',
        body: JSON.stringify({
          name: newKeyName.trim(),
          scopes: ['analytics:read', 'predictions:read', 'models:read'],
          expires_in_days: 90,
        }),
      });
      setMintedKey(created.raw_key || null);
      setNewKeyName('');
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'API key creation failed.');
    }
  };

  const handleRevokeKey = async (id: number) => {
    setError(null);
    try {
      await apiRequest(`/auth/api-keys/${id}`, { method: 'DELETE' });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed revoking API key.');
    }
  };

  const handleCreateWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newWsName.trim()) return;
    setError(null);
    try {
      await apiRequest('/auth/workspaces', {
        method: 'POST',
        body: JSON.stringify({ name: newWsName.trim() }),
      });
      setNewWsName('');
      setSavedMsg('Workspace provisioned.');
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed creating workspace.');
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSavedMsg(null);
    try {
      await apiRequest('/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({ current_password: curPw, new_password: newPw }),
      });
      setCurPw('');
      setNewPw('');
      setSavedMsg('Password updated and other sessions revoked.');
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Password change failed.');
    }
  };

  if (loading) return <LoadingState />;

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} onRetry={loadAll} />}
      {savedMsg && <SuccessBanner message={savedMsg} />}

      <ChartCard
        title="Organization & Multi-Tenant Workspaces"
        subtitle={
          user?.organization_name
            ? `Active tenant: ${user.organization_name} (${user.workspace_name || 'Default'})`
            : 'Tenant isolation enforced across datasets, ML runs, RAG documents, and audit logs'
        }
      >
        <div className="flex flex-wrap gap-2 mb-3">
          {workspaces.map((w) => (
            <div
              key={w.id}
              className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/60 text-xs"
            >
              <Building2 className="w-3.5 h-3.5 text-teal-500" />
              <span className="font-semibold">{w.name}</span>
              <span className="text-[10px] font-mono text-slate-500">/{w.slug}</span>
              {w.is_default && <StatusBadge label="Default" variant="teal" />}
            </div>
          ))}
        </div>
        {isAdmin && (
          <form onSubmit={handleCreateWorkspace} className="flex flex-wrap gap-2">
            <input
              type="text"
              value={newWsName}
              onChange={(e) => setNewWsName(e.target.value)}
              placeholder="New workspace name (e.g., EMEA Finance)"
              className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs min-w-[240px]"
            />
            <button
              type="submit"
              className="px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
            >
              Add Workspace
            </button>
          </form>
        )}
      </ChartCard>

      <ChartCard
        title="Monitoring Thresholds, Scheduler & LLM Integration"
        subtitle={isAdmin ? 'Admin controls persisted to database' : 'Admin permissions required to modify settings'}
      >
        <form onSubmit={handleSave} className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label htmlFor="s-drift" className="block text-xs font-medium mb-1">Drift Share Threshold</label>
            <input id="s-drift" type="number" step={0.05} min={0.05} max={0.95} disabled={!isAdmin} value={driftThreshold} onChange={(e) => setDriftThreshold(Number(e.target.value))} className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs" />
          </div>
          <div>
            <label htmlFor="s-psi" className="block text-xs font-medium mb-1">PSI Threshold</label>
            <input id="s-psi" type="number" step={0.05} min={0.05} max={1.0} disabled={!isAdmin} value={psiThreshold} onChange={(e) => setPsiThreshold(Number(e.target.value))} className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs" />
          </div>
          <div>
            <label htmlFor="s-perf" className="block text-xs font-medium mb-1">Performance Drop Threshold</label>
            <input id="s-perf" type="number" step={0.01} min={0.01} max={0.5} disabled={!isAdmin} value={perfThreshold} onChange={(e) => setPerfThreshold(Number(e.target.value))} className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs" />
          </div>
          <div>
            <label htmlFor="s-ourl" className="block text-xs font-medium mb-1">Ollama Base URL</label>
            <input id="s-ourl" type="text" disabled={!isAdmin} value={ollamaUrl} onChange={(e) => setOllamaUrl(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs" />
          </div>
          <div>
            <label htmlFor="s-omod" className="block text-xs font-medium mb-1">Ollama Model</label>
            <input id="s-omod" type="text" disabled={!isAdmin} value={ollamaModel} onChange={(e) => setOllamaModel(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs" />
          </div>
          <div>
            <label htmlFor="s-etl" className="block text-xs font-medium mb-1">Scheduled ETL (min, 0=off)</label>
            <input id="s-etl" type="number" min={0} max={1440} disabled={!isAdmin} value={etlInterval} onChange={(e) => setEtlInterval(Number(e.target.value))} className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs" />
          </div>
          <div>
            <label htmlFor="s-mon" className="block text-xs font-medium mb-1">Scheduled Drift Check (min, 0=off)</label>
            <input id="s-mon" type="number" min={0} max={1440} disabled={!isAdmin} value={monInterval} onChange={(e) => setMonInterval(Number(e.target.value))} className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs" />
          </div>
          <div className="md:col-span-3 flex items-center justify-between pt-2">
            {settings && (
              <span className="text-xs text-slate-500">
                DB: <strong>{settings.database_dialect}</strong> · Storage: <strong>{settings.storage_backend}</strong>
              </span>
            )}
            <button type="submit" disabled={!isAdmin || saving} className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold">
              <Save className="w-4 h-4" /> {saving ? 'Saving...' : 'Save Configuration'}
            </button>
          </div>
        </form>
      </ChartCard>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard
          title="Active Sessions & Token Rotation"
          subtitle="Rotating refresh tokens with reuse-attack revocation"
        >
          <div className="space-y-2 max-h-56 overflow-y-auto text-xs">
            {sessions.slice(0, 6).map((s) => (
              <div
                key={s.session_id}
                className="flex items-center justify-between p-2.5 rounded-lg border border-slate-200 dark:border-slate-800"
              >
                <div className="min-w-0">
                  <p className="font-mono text-[11px] truncate">{s.session_id.slice(0, 14)}...</p>
                  <p className="text-[11px] text-slate-500">
                    IP: {s.ip_address || 'local'} · {s.revoked_at ? 'Revoked' : 'Active'}
                  </p>
                </div>
                {s.is_current ? (
                  <StatusBadge label="Current" variant="success" />
                ) : s.revoked_at ? (
                  <StatusBadge label="Revoked" variant="default" />
                ) : (
                  <StatusBadge label="Active" variant="teal" />
                )}
              </div>
            ))}
          </div>
        </ChartCard>

        {!user?.is_demo && (
          <ChartCard
            title="Password Security"
            subtitle="Argon2id hashing · changing password revokes other sessions"
          >
            <form onSubmit={handleChangePassword} className="space-y-3">
              <input
                type="password"
                required
                value={curPw}
                onChange={(e) => setCurPw(e.target.value)}
                placeholder="Current password"
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
              />
              <input
                type="password"
                required
                minLength={8}
                value={newPw}
                onChange={(e) => setNewPw(e.target.value)}
                placeholder="New password (8+ chars, upper/lower/digit/symbol)"
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
              />
              <button
                type="submit"
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-900 dark:bg-blue-600 text-white text-xs font-semibold"
              >
                <Lock className="w-3.5 h-3.5" /> Update Password
              </button>
            </form>
          </ChartCard>
        )}
      </div>

      {canMintKey && (
        <ChartCard
          title="Scoped API Keys"
          subtitle="Least-privilege X-API-Key credentials scoped to your organization"
        >
          <form onSubmit={handleMintKey} className="flex flex-wrap gap-2 mb-3">
            <input
              type="text"
              value={newKeyName}
              onChange={(e) => setNewKeyName(e.target.value)}
              placeholder="Key name (e.g., PowerBI-CI-Reader)"
              className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs min-w-[240px]"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold"
            >
              <KeyRound className="w-3.5 h-3.5" /> Create API Key
            </button>
          </form>
          {mintedKey && (
            <div className="mb-3 p-3 rounded-lg bg-amber-50 dark:bg-amber-950/40 border border-amber-300 dark:border-amber-800 text-xs">
              <p className="font-semibold text-amber-800 dark:text-amber-200 mb-1">
                Copy this key now — it will not be shown again:
              </p>
              <code className="font-mono break-all text-[11px]">{mintedKey}</code>
            </div>
          )}
          <div className="space-y-2 text-xs">
            {apiKeys.map((k) => (
              <div
                key={k.id}
                className="flex items-center justify-between p-2.5 rounded-lg border border-slate-200 dark:border-slate-800"
              >
                <div>
                  <span className="font-semibold">{k.name}</span>{' '}
                  <code className="font-mono text-[11px] text-slate-500">{k.key_prefix}...</code>
                  <p className="text-[11px] text-slate-500">{k.scopes_json.join(', ')}</p>
                </div>
                {k.revoked_at ? (
                  <StatusBadge label="Revoked" variant="default" />
                ) : (
                  <button
                    type="button"
                    onClick={() => handleRevokeKey(k.id)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40"
                  >
                    <Trash2 className="w-3.5 h-3.5" /> Revoke
                  </button>
                )}
              </div>
            ))}
          </div>
        </ChartCard>
      )}

      {isAdmin && (
        <ChartCard title="RBAC User Administration" subtitle="Manage organization user roles (admin, analyst, viewer)">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                  <th className="py-2 pr-3">Name</th>
                  <th className="py-2 pr-3">Email</th>
                  <th className="py-2 pr-3">Role</th>
                  <th className="py-2">Update</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="py-2 pr-3 font-medium">{u.full_name}</td>
                    <td className="py-2 pr-3 font-mono">{u.email}</td>
                    <td className="py-2 pr-3"><StatusBadge label={u.role} variant="teal" /></td>
                    <td className="py-2">
                      <div className="inline-flex items-center gap-1.5">
                        <Shield className="w-3.5 h-3.5 text-slate-400" />
                        <select value={u.role} aria-label={`Role for ${u.email}`} onChange={(e) => handleRoleChange(u.id, e.target.value as UserRole)} className="px-2 py-1 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs">
                          <option value="admin">admin</option>
                          <option value="analyst">analyst</option>
                          <option value="viewer">viewer</option>
                        </select>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </ChartCard>
      )}
    </div>
  );
};
