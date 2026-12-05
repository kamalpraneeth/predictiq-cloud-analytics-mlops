import React, { useCallback, useEffect, useState } from 'react';
import { Award, CheckCircle2, GitBranch, RotateCcw, ShieldCheck } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import {
  ChartCard,
  EmptyState,
  ErrorBanner,
  LoadingState,
  StatusBadge,
  SuccessBanner,
} from '../components/ui/Primitives';
import type { MLModelRunItem } from '../types';

interface RegistryData {
  runs: MLModelRunItem[];
  mlflow_registered_models: Array<{
    name: string;
    aliases: Record<string, string>;
    versions: Array<{ version: string; run_id: string; status: string }>;
  }>;
}

export const ModelRegistryPage: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'admin';

  const [data, setData] = useState<RegistryData | null>(null);
  const [loading, setLoading] = useState(true);
  const [actingId, setActingId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const loadRegistry = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await apiRequest<RegistryData>('/models/registry'));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed loading model registry.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadRegistry();
  }, [loadRegistry]);

  const handleGovernanceAction = async (runId: number, action: 'promote' | 'rollback') => {
    setActingId(runId);
    setError(null);
    setSuccess(null);
    try {
      const updated = await apiRequest<MLModelRunItem>(`/models/${runId}/${action}`, {
        method: 'POST',
        body: JSON.stringify({
          reason:
            action === 'promote'
              ? 'Evaluated and promoted via Model Registry'
              : 'Rolled back via Model Registry governance',
        }),
      });
      setSuccess(
        `${action === 'promote' ? 'Promoted' : 'Rolled back to'} ${updated.algorithm} (#${updated.id}, v${updated.model_version}) for ${updated.task_type}.`
      );
      await loadRegistry();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Model ${action} failed.`);
    } finally {
      setActingId(null);
    }
  };

  if (loading) return <LoadingState label="Querying MLflow Model Registry..." />;
  const champions = (data?.runs || []).filter((r) => r.is_champion);

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} onRetry={loadRegistry} />}
      {success && <SuccessBanner message={success} />}

      <div className="rounded-xl border border-amber-200 dark:border-amber-900/60 bg-amber-50/70 dark:bg-amber-950/30 px-4 py-2.5 text-xs text-amber-800 dark:text-amber-200">
        <strong>Dataset Scope Separation:</strong> Seeded registry runs below are{' '}
        <code className="font-mono">[SYNTHETIC DEMO]</code> evaluations (e.g., Churn LogReg test ROC-AUC 0.7627, Ridge Forecast test RMSE 9272.34). Independent public benchmarks (IBM Telco Churn XGBoost val ROC-AUC 0.8512, UCI Online Retail Ridge val RMSE 425.58, UCI/WDBC Anomaly ROC-AUC 0.9318) are documented separately in{' '}
        <code className="font-mono">docs/evaluation_comparison.json</code>.
      </div>

      <ChartCard title="Active Champion Models" subtitle="Models serving production inference; retrained models never auto-promote without evaluation">
        {champions.length === 0 ? (
          <EmptyState title="No champion models active" description="Train models to populate the MLflow registry." />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
            {champions.map((c) => (
              <div key={c.id} className="p-4 rounded-xl border border-teal-200 dark:border-teal-900 bg-teal-50/40 dark:bg-teal-950/20">
                <div className="flex items-center justify-between mb-1.5">
                  <span className="text-[11px] font-semibold uppercase text-teal-700 dark:text-teal-300">{c.task_type}</span>
                  <Award className="w-4 h-4 text-teal-600" />
                </div>
                <p className="text-base font-bold">{c.algorithm}</p>
                <p className="text-xs text-slate-600 dark:text-slate-300 mt-1">
                  {c.primary_metric_name}: <strong>{c.primary_metric_value}</strong>
                </p>
                <p className="text-[11px] text-slate-500 mt-2 font-mono">
                  Version {c.model_version || 'v1'} · MLflow {c.mlflow_run_id?.slice(0, 8) || 'local'}
                </p>
              </div>
            ))}
          </div>
        )}
      </ChartCard>

      <ChartCard title="MLflow Registered Models" subtitle="Synchronized from MLflow database-backed Model Registry">
        {(data?.mlflow_registered_models || []).length === 0 ? (
          <EmptyState title="MLflow registry empty" description="Train any ML model to log & register versions." />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {data!.mlflow_registered_models.map((rm) => (
              <div key={rm.name} className="p-4 rounded-xl border border-slate-200 dark:border-slate-800">
                <div className="flex items-center justify-between mb-2">
                  <span className="font-semibold text-xs flex items-center gap-1.5">
                    <GitBranch className="w-4 h-4 text-blue-500" /> {rm.name}
                  </span>
                  <StatusBadge label={`${rm.versions.length} version(s)`} variant="info" />
                </div>
                <div className="space-y-1 text-[11px]">
                  {rm.versions.slice(0, 4).map((v) => (
                    <div key={v.version} className="flex justify-between py-1 border-b border-slate-100 dark:border-slate-800 last:border-0">
                      <span className="font-mono">v{v.version} · {v.run_id.slice(0, 10)}</span>
                      <span className="text-teal-600 dark:text-teal-400">
                        {Object.entries(rm.aliases || {}).filter(([, ver]) => ver === v.version).map(([al]) => `@${al}`).join(' ') || v.status}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </ChartCard>

      <ChartCard
        title="Model Version Promotion & Rollback Ledger"
        subtitle={isAdmin ? 'Admin controls: Promote evaluated challenger or rollback to previous stable version' : 'Admin role required for promotion/rollback'}
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                <th className="py-2 pr-3">ID</th>
                <th className="py-2 pr-3">Task</th>
                <th className="py-2 pr-3">Algorithm</th>
                <th className="py-2 pr-3">Metric</th>
                <th className="py-2 pr-3">Version</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 text-right">Governance</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {(data?.runs || []).map((r) => (
                <tr key={r.id}>
                  <td className="py-2.5 pr-3 font-mono">#{r.id}</td>
                  <td className="py-2.5 pr-3">{r.task_type}</td>
                  <td className="py-2.5 pr-3 font-semibold">{r.algorithm}</td>
                  <td className="py-2.5 pr-3 font-mono">{r.primary_metric_name}: <strong>{r.primary_metric_value}</strong></td>
                  <td className="py-2.5 pr-3 font-mono">{(r.model_version || '1').startsWith('v') ? r.model_version : `v${r.model_version || '1'}`}</td>
                  <td className="py-2.5 pr-3">
                    <StatusBadge label={r.is_champion ? 'Champion' : 'Candidate'} variant={r.is_champion ? 'success' : 'default'} />
                  </td>
                  <td className="py-2.5 text-right">
                    {r.is_champion ? (
                      <span className="inline-flex items-center gap-1 text-teal-600 text-[11px] font-medium">
                        <CheckCircle2 className="w-3.5 h-3.5" /> Active Champion
                      </span>
                    ) : (
                      <div className="inline-flex gap-1.5">
                        <button
                          type="button"
                          disabled={!isAdmin || actingId === r.id}
                          onClick={() => handleGovernanceAction(r.id, 'promote')}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-blue-200 dark:border-blue-800 text-blue-600 hover:bg-blue-50 dark:hover:bg-blue-950 disabled:opacity-40 text-[11px]"
                        >
                          <ShieldCheck className="w-3.5 h-3.5" /> Promote
                        </button>
                        <button
                          type="button"
                          disabled={!isAdmin || actingId === r.id}
                          onClick={() => handleGovernanceAction(r.id, 'rollback')}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-amber-200 dark:border-amber-800 text-amber-600 hover:bg-amber-50 dark:hover:bg-amber-950 disabled:opacity-40 text-[11px]"
                        >
                          <RotateCcw className="w-3.5 h-3.5" /> Rollback
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </ChartCard>
    </div>
  );
};
