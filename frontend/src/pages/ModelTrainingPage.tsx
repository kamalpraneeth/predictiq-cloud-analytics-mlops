import React, { useCallback, useEffect, useState } from 'react';
import { Cpu, Play, RefreshCw } from 'lucide-react';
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

export const ModelTrainingPage: React.FC = () => {
  const { user } = useAuth();
  const canTrain = user?.role === 'admin' || user?.role === 'analyst';

  const [runs, setRuns] = useState<MLModelRunItem[]>([]);
  const [taskType, setTaskType] = useState('churn_prediction');
  const [filterTask, setFilterTask] = useState('All');
  const [runAsync, setRunAsync] = useState(false);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadRuns = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = filterTask !== 'All' ? `?task_type=${filterTask}` : '';
      setRuns(await apiRequest<MLModelRunItem[]>(`/training/runs${qs}`));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed loading training runs.');
    } finally {
      setLoading(false);
    }
  }, [filterTask]);

  useEffect(() => {
    loadRuns();
  }, [loadRuns]);

  const handleLaunch = async () => {
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<MLModelRunItem[]>('/training/run', {
        method: 'POST',
        body: JSON.stringify({ task_type: taskType, run_async: runAsync }),
      });
      setNotice(
        runAsync
          ? `Background job ${res[0]?.job_id} queued. Refresh to check completion.`
          : `Completed training ${res.length} model(s) for ${taskType} and logged experiments to MLflow.`
      );
      await loadRuns();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Training failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} onRetry={loadRuns} />}
      {notice && <SuccessBanner message={notice} />}

      <ChartCard
        title="ML Training & MLflow Experiment Tracking"
        subtitle="Execute reproducible pipelines outside request blocking with automatic MLflow experiment logging"
      >
        <div className="flex flex-wrap items-end gap-4">
          <div>
            <label htmlFor="mt-task" className="block text-[11px] text-slate-500 mb-1">Task Pipeline</label>
            <select id="mt-task" value={taskType} onChange={(e) => setTaskType(e.target.value)} className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs">
              <option value="churn_prediction">Customer Churn (LogReg / RF / XGBoost)</option>
              <option value="sales_forecasting">Sales Forecasting (5-Model Suite)</option>
              <option value="customer_segmentation">Customer Segmentation (RFM K-Means)</option>
              <option value="anomaly_detection">Anomaly Detection (Isolation Forest)</option>
            </select>
          </div>
          <label className="inline-flex items-center gap-2 text-xs pb-2">
            <input type="checkbox" checked={runAsync} onChange={(e) => setRunAsync(e.target.checked)} />
            Background Job Queue
          </label>
          <button
            type="button"
            disabled={!canTrain || submitting}
            onClick={handleLaunch}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold"
          >
            <Play className="w-4 h-4" />
            {submitting ? 'Executing...' : 'Run Training Pipeline'}
          </button>
        </div>
      </ChartCard>

      <ChartCard
        title="Experiment Run Ledger"
        subtitle="Metrics, dataset versions, training durations, and MLflow run IDs"
        action={
          <div className="flex items-center gap-2">
            <select value={filterTask} onChange={(e) => setFilterTask(e.target.value)} className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs">
              <option value="All">All Tasks</option>
              <option value="churn_prediction">Churn</option>
              <option value="sales_forecasting">Forecasting</option>
              <option value="customer_segmentation">Segmentation</option>
              <option value="anomaly_detection">Anomaly Detection</option>
            </select>
            <button type="button" onClick={loadRuns} className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700" title="Refresh">
              <RefreshCw className="w-4 h-4" />
            </button>
          </div>
        }
      >
        {loading ? (
          <LoadingState />
        ) : runs.length === 0 ? (
          <EmptyState title="No experiments logged" description="Launch a training pipeline above." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                  <th className="py-2 pr-3">Job / ID</th>
                  <th className="py-2 pr-3">Task</th>
                  <th className="py-2 pr-3">Algorithm</th>
                  <th className="py-2 pr-3">Primary Metric</th>
                  <th className="py-2 pr-3">Dataset Ver</th>
                  <th className="py-2 pr-3 text-right">Duration</th>
                  <th className="py-2 pr-3">MLflow Run</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {runs.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2.5 pr-3 font-mono text-[11px]">#{r.id} ({r.job_id})</td>
                    <td className="py-2.5 pr-3">{r.task_type}</td>
                    <td className="py-2.5 pr-3 font-semibold inline-flex items-center gap-1.5">
                      <Cpu className="w-3.5 h-3.5 text-blue-500" /> {r.algorithm}
                    </td>
                    <td className="py-2.5 pr-3 font-mono">{r.primary_metric_name}: <strong>{r.primary_metric_value ?? '—'}</strong></td>
                    <td className="py-2.5 pr-3 font-mono">{r.dataset_version || 'v1'}</td>
                    <td className="py-2.5 pr-3 text-right">{r.training_duration_sec != null ? `${r.training_duration_sec}s` : '—'}</td>
                    <td className="py-2.5 pr-3 font-mono text-[11px]">{r.mlflow_run_id ? r.mlflow_run_id.slice(0, 10) : 'local'}</td>
                    <td className="py-2.5">
                      <StatusBadge label={r.is_champion ? 'Champion' : r.status} variant={r.is_champion ? 'success' : r.status === 'completed' ? 'teal' : 'warning'} />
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
