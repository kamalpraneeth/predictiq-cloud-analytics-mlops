import React, { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Play, ShieldCheck, Sparkles } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import {
  ChartCard,
  EmptyState,
  ErrorBanner,
  KpiCard,
  LoadingState,
  StatusBadge,
} from '../components/ui/Primitives';
import type { DatasetItem, ETLRunItem } from '../types';

export const EtlPipelinesPage: React.FC = () => {
  const { user } = useAuth();
  const canEdit = user?.role === 'admin' || user?.role === 'analyst';

  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [runs, setRuns] = useState<ETLRunItem[]>([]);
  const [selectedId, setSelectedId] = useState<number | ''>('');
  const [loadMode, setLoadMode] = useState<'incremental' | 'full'>('incremental');
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ds, r] = await Promise.all([
        apiRequest<DatasetItem[]>('/datasets'),
        apiRequest<ETLRunItem[]>('/etl/runs'),
      ]);
      setDatasets(ds);
      setRuns(r);
      if (ds.length > 0 && selectedId === '') setSelectedId(ds[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed loading ETL state.');
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleRun = async () => {
    if (!selectedId) return;
    setRunning(true);
    setError(null);
    try {
      await apiRequest('/etl/run', {
        method: 'POST',
        body: JSON.stringify({ dataset_id: Number(selectedId), load_mode: loadMode }),
      });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'ETL run failed.');
    } finally {
      setRunning(false);
    }
  };

  if (loading) return <LoadingState />;
  const selected = datasets.find((d) => d.id === Number(selectedId));
  const qr = selected?.quality_report_json;

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} onRetry={loadAll} />}

      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label htmlFor="etl-ds" className="block text-xs font-medium mb-1">Dataset</label>
            <select
              id="etl-ds"
              value={selectedId}
              onChange={(e) => setSelectedId(Number(e.target.value))}
              className="min-w-[260px] px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
            >
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>#{d.id} — {d.name} [{d.version}]</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="etl-mode" className="block text-xs font-medium mb-1">Warehouse Load Mode</label>
            <select
              id="etl-mode"
              value={loadMode}
              onChange={(e) => setLoadMode(e.target.value as 'incremental' | 'full')}
              className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
            >
              <option value="incremental">Incremental (Idempotent)</option>
              <option value="full">Full Refresh</option>
            </select>
          </div>
          <button
            type="button"
            disabled={!canEdit || !selectedId || running}
            onClick={handleRun}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold"
          >
            <Play className="w-4 h-4" />
            {running ? 'Running ETL...' : 'Execute ETL Pipeline'}
          </button>
        </div>
        <p className="text-[11px] text-slate-500 max-w-md">
          Quality Score = 0.35×Completeness + 0.20×Uniqueness + 0.30×Validity + 0.15×Consistency
        </p>
      </div>

      {qr && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <KpiCard title="Overall Quality" value={`${qr.overall_score}%`} subtitle={selected?.status || ''} icon={<ShieldCheck className="w-5 h-5" />} />
            <KpiCard title="Completeness" value={`${qr.completeness_score}%`} subtitle={`${qr.missing_cells} missing cells`} icon={<CheckCircle2 className="w-5 h-5" />} />
            <KpiCard title="Uniqueness" value={`${qr.uniqueness_score}%`} subtitle={`${qr.duplicate_rows} duplicates`} icon={<Sparkles className="w-5 h-5" />} />
            <KpiCard title="Schema Validity" value={`${qr.validity_score}%`} subtitle={`${qr.schema_errors.length} errors`} icon={<ShieldCheck className="w-5 h-5" />} />
            <KpiCard title="Outlier Rate" value={`${qr.outlier_pct}%`} subtitle={`${qr.outlier_count} IQR rows`} icon={<ShieldCheck className="w-5 h-5" />} />
          </div>

          <ChartCard title="Schema & Column Audit" subtitle={qr.formula_notes}>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                    <th className="py-2 pr-4">Column</th>
                    <th className="py-2 pr-4">Dtype</th>
                    <th className="py-2 pr-4 text-right">Missing</th>
                    <th className="py-2 pr-4 text-right">Missing %</th>
                    <th className="py-2 text-right">Distinct</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {qr.column_stats.map((c) => (
                    <tr key={c.column}>
                      <td className="py-2 pr-4 font-mono">{c.column}</td>
                      <td className="py-2 pr-4 text-slate-500">{c.dtype}</td>
                      <td className="py-2 pr-4 text-right tabular-nums">{c.missing_count}</td>
                      <td className="py-2 pr-4 text-right tabular-nums">{c.missing_pct}%</td>
                      <td className="py-2 text-right tabular-nums">{c.unique_count.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </ChartCard>
        </>
      )}

      <ChartCard title="ETL Execution & Lineage History" subtitle="Idempotent warehouse loading audit">
        {runs.length === 0 ? (
          <EmptyState title="No ETL runs recorded" description="Select a dataset above and click Execute ETL Pipeline." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                  <th className="py-2 pr-3">Run</th>
                  <th className="py-2 pr-3">Dataset</th>
                  <th className="py-2 pr-3">Mode</th>
                  <th className="py-2 pr-3 text-right">In → Out (New)</th>
                  <th className="py-2 pr-3 text-right">Quality Δ</th>
                  <th className="py-2 pr-3">Engineered Features</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {runs.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2.5 pr-3 font-mono">#{r.id}</td>
                    <td className="py-2.5 pr-3 font-medium">{r.dataset_name}</td>
                    <td className="py-2.5 pr-3">{r.load_mode} ({r.trigger_mode})</td>
                    <td className="py-2.5 pr-3 text-right tabular-nums">
                      {r.rows_in} → {r.rows_out} (+{r.rows_inserted})
                    </td>
                    <td className="py-2.5 pr-3 text-right font-semibold">
                      {r.quality_score_before ?? '—'}% → <span className="text-teal-600 dark:text-teal-400">{r.quality_score_after ?? '—'}%</span>
                    </td>
                    <td className="py-2.5 pr-3">
                      <div className="flex flex-wrap gap-1">
                        {(r.features_engineered || []).map((f) => (
                          <StatusBadge key={f} label={f} variant="teal" />
                        ))}
                      </div>
                    </td>
                    <td className="py-2.5">
                      <StatusBadge label={r.status} variant={r.status === 'completed' ? 'success' : 'danger'} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </ChartCard>
    </div>
  );
};
