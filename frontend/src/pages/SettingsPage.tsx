import React, { useCallback, useEffect, useState } from 'react';
import { Save, Shield } from 'lucide-react';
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

export const SettingsPage: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'admin';

  const [settings, setSettings] = useState<RuntimeSettings | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [driftThreshold, setDriftThreshold] = useState(0.3);
  const [psiThreshold, setPsiThreshold] = useState(0.2);
  const [perfThreshold, setPerfThreshold] = useState(0.05);
  const [ollamaUrl, setOllamaUrl] = useState('http://localhost:11434');
  const [ollamaModel, setOllamaModel] = useState('llama3.2:1b');
  const [etlInterval, setEtlInterval] = useState(0);
  const [monInterval, setMonInterval] = useState(0);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const s = await apiRequest<RuntimeSettings>('/settings');
      setSettings(s);
      setDriftThreshold(s.drift_share_threshold);
      setPsiThreshold(s.psi_threshold);
      setPerfThreshold(s.performance_drop_threshold);
      setOllamaUrl(s.ollama.base_url);
      setOllamaModel(s.ollama.model);
      if (isAdmin) {
        setUsers(await apiRequest<User[]>('/auth/users'));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed loading settings.');
    } finally {
      setLoading(false);
    }
  }, [isAdmin]);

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

  if (loading) return <LoadingState />;

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} onRetry={loadAll} />}
      {savedMsg && <SuccessBanner message={savedMsg} />}

      <ChartCard
        title="Monitoring Thresholds, Scheduler & Ollama Integration"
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

      {isAdmin && (
        <ChartCard title="RBAC User Administration" subtitle="Manage user roles (admin, analyst, viewer)">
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
