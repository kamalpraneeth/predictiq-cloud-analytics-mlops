import React, { useCallback, useEffect, useState } from 'react';
import { Activity, Play, ShieldAlert } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { PlotlyChart } from '../components/ui/PlotlyChart';
import {
  ChartCard,
  EmptyState,
  ErrorBanner,
  KpiCard,
  LoadingState,
  StatusBadge,
  SyntheticNoticeBanner,
} from '../components/ui/Primitives';

interface AnomalyData {
  has_predictions: boolean;
  is_synthetic: boolean;
  summary: {
    transactions_scored?: number;
    anomalies_detected?: number;
    anomaly_rate_pct?: number;
    max_anomaly_score?: number;
  };
  predictions: {
    score_distribution?: Array<{ bucket: string; count: number }>;
    scatter_points?: Array<{
      transaction_id: string;
      amount: number;
      distance_from_home_km: number;
      anomaly_score: number;
      is_anomaly: boolean;
    }>;
    flagged_transactions?: Array<{
      transaction_id: string;
      customer_id: string;
      category: string;
      region: string;
      amount: number;
      velocity_24h: number;
      anomaly_score: number;
      explanation: string;
    }>;
  };
}

export const AnomalyDetectionPage: React.FC = () => {
  const { user } = useAuth();
  const canTrain = user?.role === 'admin' || user?.role === 'analyst';

  const [data, setData] = useState<AnomalyData | null>(null);
  const [contamination, setContamination] = useState(0.05);
  const [loading, setLoading] = useState(true);
  const [training, setTraining] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await apiRequest<AnomalyData>('/predictions/latest/anomaly_detection'));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed loading anomaly telemetry.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleTrain = async () => {
    setTraining(true);
    setError(null);
    try {
      await apiRequest('/training/run', {
        method: 'POST',
        body: JSON.stringify({ task_type: 'anomaly_detection', contamination, run_async: false }),
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Anomaly scan failed.');
    } finally {
      setTraining(false);
    }
  };

  if (loading) return <LoadingState label="Loading Isolation Forest scores..." />;

  const pts = data?.predictions?.scatter_points || [];
  const normalPts = pts.filter((p) => !p.is_anomaly);
  const anomPts = pts.filter((p) => p.is_anomaly);

  return (
    <div className="space-y-6">
      <SyntheticNoticeBanner visible={Boolean(data?.is_synthetic)} />
      {error && <ErrorBanner message={error} onRetry={loadData} />}

      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label htmlFor="an-cont" className="block text-[11px] text-slate-500 mb-1">Contamination Threshold</label>
            <select id="an-cont" value={contamination} onChange={(e) => setContamination(Number(e.target.value))} className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs">
              <option value={0.03}>3% Strict</option>
              <option value={0.05}>5% Standard</option>
              <option value={0.08}>8% Sensitive</option>
            </select>
          </div>
          <button
            type="button"
            disabled={!canTrain || training}
            onClick={handleTrain}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold"
          >
            <Play className="w-4 h-4" />
            {training ? 'Scanning...' : 'Run Isolation Forest'}
          </button>
        </div>
        <span className="text-[11px] text-slate-500">
          Flags statistical transaction deviations for review — not confirmed fraud
        </span>
      </div>

      {!data?.has_predictions ? (
        <EmptyState title="No anomaly scan run yet" description="Load transaction telemetry and run Isolation Forest." />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <KpiCard title="Transactions Scanned" value={(data.summary.transactions_scored || 0).toLocaleString()} icon={<Activity className="w-5 h-5" />} />
            <KpiCard title="Flagged Deviations" value={String(data.summary.anomalies_detected ?? 0)} subtitle={`${data.summary.anomaly_rate_pct ?? 0}% rate`} icon={<ShieldAlert className="w-5 h-5" />} />
            <KpiCard title="Peak Anomaly Score" value={String(data.summary.max_anomaly_score ?? '—')} icon={<ShieldAlert className="w-5 h-5" />} />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <ChartCard title="Anomaly Score Distribution" subtitle="Scores > 0 exceed isolation decision boundary">
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.predictions.score_distribution || []}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="bucket" tick={{ fontSize: 9 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar isAnimationActive={false} dataKey="count" name="Transactions" fill="#e11d48" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard title="Amount vs Distance Isolation Scatter (Plotly)" subtitle="Baseline (blue) vs isolated deviations (rose)">
              <PlotlyChart
                height={256}
                data={[
                  {
                    x: normalPts.map((p) => p.distance_from_home_km),
                    y: normalPts.map((p) => p.amount),
                    type: 'scatter',
                    mode: 'markers',
                    name: 'Baseline',
                    marker: { color: '#2563eb', opacity: 0.55, size: 6 },
                  },
                  {
                    x: anomPts.map((p) => p.distance_from_home_km),
                    y: anomPts.map((p) => p.amount),
                    type: 'scatter',
                    mode: 'markers',
                    name: 'Flagged Anomaly',
                    marker: { color: '#e11d48', size: 8 },
                  },
                ]}
                layout={{ xaxis: { title: 'Distance (km)' }, yaxis: { title: 'Amount ($)' } }}
              />
            </ChartCard>
          </div>

          <ChartCard title="Flagged Unusual Transactions & Statistical Explanations" subtitle="Ordered by Isolation Forest score">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                    <th className="py-2 pr-3">Transaction</th>
                    <th className="py-2 pr-3">Customer</th>
                    <th className="py-2 pr-3 text-right">Amount</th>
                    <th className="py-2 pr-3 text-right">Score</th>
                    <th className="py-2">Deviation Explanation</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {(data.predictions.flagged_transactions || []).slice(0, 15).map((tx) => (
                    <tr key={tx.transaction_id}>
                      <td className="py-2 pr-3 font-mono font-semibold">{tx.transaction_id}</td>
                      <td className="py-2 pr-3 font-mono">{tx.customer_id}</td>
                      <td className="py-2 pr-3 text-right font-semibold text-rose-600 dark:text-rose-400">${tx.amount.toLocaleString()}</td>
                      <td className="py-2 pr-3 text-right"><StatusBadge label={String(tx.anomaly_score)} variant="danger" /></td>
                      <td className="py-2 text-slate-600 dark:text-slate-300">{tx.explanation}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </ChartCard>
        </>
      )}
    </div>
  );
};
