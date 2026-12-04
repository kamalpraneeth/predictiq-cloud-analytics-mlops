import React, { useCallback, useEffect, useState } from 'react';
import { Activity, AlertTriangle, CheckCircle2, Play, RefreshCw } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import {
  ChartCard,
  EmptyState,
  ErrorBanner,
  KpiCard,
  LoadingState,
  StatusBadge,
  SuccessBanner,
} from '../components/ui/Primitives';
import type { MonitoringReportItem } from '../types';

export const ModelMonitoringPage: React.FC = () => {
  const { user } = useAuth();
  const canRun = user?.role === 'admin' || user?.role === 'analyst';

  const [reports, setReports] = useState<MonitoringReportItem[]>([]);
  const [domain, setDomain] = useState<'customer_churn' | 'retail_transactions' | 'anomaly_transactions'>('customer_churn');
  const [threshold, setThreshold] = useState(0.3);
  const [simulateShift, setSimulateShift] = useState(false);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [retraining, setRetraining] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadReports = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setReports(await apiRequest<MonitoringReportItem[]>('/monitoring/reports'));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed loading monitoring reports.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  const handleRun = async () => {
    setRunning(true);
    setError(null);
    setNotice(null);
    try {
      const rep = await apiRequest<MonitoringReportItem>('/monitoring/run', {
        method: 'POST',
        body: JSON.stringify({ task_type: domain, drift_threshold: threshold, simulate_shift: simulateShift }),
      });
      setNotice(`Evidently drift check completed (${rep.task_type}): drift share ${(rep.drift_share * 100).toFixed(1)}%, avg PSI ${rep.avg_psi}.`);
      await loadReports();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Monitoring check failed.');
    } finally {
      setRunning(false);
    }
  };

  const handleManualRetrain = async (d: string) => {
    const map: Record<string, string> = {
      customer_churn: 'churn_prediction',
      retail_transactions: 'sales_forecasting',
      anomaly_transactions: 'anomaly_detection',
    };
    setRetraining(true);
    setError(null);
    setNotice(null);
    try {
      await apiRequest('/training/run', {
        method: 'POST',
        body: JSON.stringify({ task_type: map[d] || 'churn_prediction', run_async: false }),
      });
      setNotice('Manual retraining finished. Candidate models registered in Model Registry for evaluation.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Retraining failed.');
    } finally {
      setRetraining(false);
    }
  };

  if (loading) return <LoadingState label="Loading Evidently monitoring telemetry..." />;
  const latest = reports[0] || null;
  const featRows = latest
    ? Object.entries(latest.feature_drift_json || {}).map(([feature, s]) => ({
        feature,
        psi: Number(s.psi || 0),
        wasserstein: Number(s.wasserstein || 0),
        drift_score: Number(s.drift_score || 0),
        drift_detected: Boolean(s.drift_detected),
        stattest_name: s.stattest_name,
      }))
    : [];

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} onRetry={loadReports} />}
      {notice && <SuccessBanner message={notice} />}

      <ChartCard title="Evidently AI Drift, PSI & Performance Monitoring" subtitle="Separates input feature drift, prediction drift, and ground-truth performance degradation">
        <div className="flex flex-wrap items-end gap-4">
          <div>
            <label htmlFor="mon-dom" className="block text-[11px] text-slate-500 mb-1">Domain</label>
            <select id="mon-dom" value={domain} onChange={(e) => setDomain(e.target.value as 'customer_churn' | 'retail_transactions' | 'anomaly_transactions')} className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs">
              <option value="customer_churn">Customer Churn Features</option>
              <option value="retail_transactions">Retail Sales Telemetry</option>
              <option value="anomaly_transactions">Anomaly Transactions</option>
            </select>
          </div>
          <div>
            <label htmlFor="mon-th" className="block text-[11px] text-slate-500 mb-1">Drift Share Threshold</label>
            <input id="mon-th" type="number" min={0.05} max={0.95} step={0.05} value={threshold} onChange={(e) => setThreshold(Number(e.target.value))} className="w-28 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs" />
          </div>
          <label className="inline-flex items-center gap-2 text-xs pb-2">
            <input type="checkbox" checked={simulateShift} onChange={(e) => setSimulateShift(e.target.checked)} />
            Simulate Covariate Drift
          </label>
          <button type="button" disabled={!canRun || running} onClick={handleRun} className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold">
            <Play className="w-4 h-4" />
            {running ? 'Analyzing...' : 'Run Evidently Check'}
          </button>
          {latest && (
            <button type="button" disabled={!canRun || retraining} onClick={() => handleManualRetrain(latest.task_type)} className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-amber-300 dark:border-amber-700 text-amber-700 dark:text-amber-300 text-xs font-semibold">
              <RefreshCw className="w-4 h-4" />
              {retraining ? 'Retraining...' : 'Trigger Manual Retrain'}
            </button>
          )}
        </div>
      </ChartCard>

      {!latest ? (
        <EmptyState title="No drift checks executed" description="Click Run Evidently Check above to compute KS, PSI, and Wasserstein metrics." />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <KpiCard title="Drift Share" value={`${(latest.drift_share * 100).toFixed(1)}%`} subtitle={`Threshold ${(latest.drift_threshold * 100).toFixed(0)}%`} icon={<Activity className="w-5 h-5" />} />
            <KpiCard title="Average PSI" value={String(latest.avg_psi)} subtitle={`${latest.drifted_features_count} / ${latest.total_features_count} drifted`} icon={<AlertTriangle className="w-5 h-5" />} />
            <KpiCard title="Feature Drift Status" value={latest.dataset_drift_detected ? 'Drift Detected' : 'Healthy'} icon={latest.dataset_drift_detected ? <AlertTriangle className="w-5 h-5 text-rose-500" /> : <CheckCircle2 className="w-5 h-5 text-teal-500" />} />
            <KpiCard title="Retraining Advisory" value={latest.retraining_recommended ? 'Recommended' : 'Stable'} subtitle={latest.task_type} icon={<RefreshCw className="w-5 h-5" />} />
          </div>

          <div className="p-4 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-xs space-y-1">
            <p><strong>Assessment:</strong> {latest.recommendation_reason}</p>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <ChartCard title="Feature PSI Comparison" subtitle="Population Stability Index (PSI >= 0.20 indicates significant shift)">
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={featRows} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis type="number" tick={{ fontSize: 10 }} />
                    <YAxis type="category" dataKey="feature" width={140} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar isAnimationActive={false} dataKey="psi" name="PSI" fill="#2563eb" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard title="Feature Drift Audit (Evidently + KS + Wasserstein)" subtitle="Per-column statistical test details">
              <div className="overflow-x-auto max-h-64">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                      <th className="py-2 pr-3">Feature</th>
                      <th className="py-2 pr-3">Test</th>
                      <th className="py-2 pr-3 text-right">PSI</th>
                      <th className="py-2 pr-3 text-right">Wasserstein</th>
                      <th className="py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {featRows.map((r) => (
                      <tr key={r.feature}>
                        <td className="py-2 pr-3 font-mono">{r.feature}</td>
                        <td className="py-2 pr-3 text-slate-500">{r.stattest_name}</td>
                        <td className="py-2 pr-3 text-right tabular-nums">{r.psi.toFixed(4)}</td>
                        <td className="py-2 pr-3 text-right tabular-nums">{r.wasserstein.toFixed(2)}</td>
                        <td className="py-2">
                          <StatusBadge label={r.drift_detected ? 'Drifted' : 'Stable'} variant={r.drift_detected ? 'danger' : 'success'} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </ChartCard>
          </div>
        </>
      )}
    </div>
  );
};
