import React, { useCallback, useEffect, useState } from 'react';
import { Layers, Play, Sparkles, Users } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import {
  ChartCard,
  EmptyState,
  ErrorBanner,
  KpiCard,
  LoadingState,
  StatusBadge,
  SyntheticNoticeBanner,
} from '../components/ui/Primitives';

interface SegmentationData {
  has_predictions: boolean;
  is_synthetic: boolean;
  summary: { total_customers?: number; n_clusters?: number; silhouette_score?: number };
  predictions: {
    segment_profiles?: Array<{
      cluster_id: number;
      segment_name: string;
      customer_count: number;
      avg_recency_days: number;
      avg_frequency: number;
      avg_monetary: number;
      total_revenue: number;
      revenue_share_pct: number;
      description: string;
      recommended_action: string;
    }>;
  };
  champion_model?: {
    extra_payload?: { elbow_curve?: Array<{ k: number; inertia: number; silhouette_score: number }> };
  } | null;
}

export const SegmentationPage: React.FC = () => {
  const { user } = useAuth();
  const canTrain = user?.role === 'admin' || user?.role === 'analyst';

  const [data, setData] = useState<SegmentationData | null>(null);
  const [nClusters, setNClusters] = useState('auto');
  const [loading, setLoading] = useState(true);
  const [training, setTraining] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await apiRequest<SegmentationData>('/predictions/latest/customer_segmentation'));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed loading segmentation.');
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
        body: JSON.stringify({
          task_type: 'customer_segmentation',
          n_clusters: nClusters === 'auto' ? null : Number(nClusters),
          run_async: false,
        }),
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Segmentation failed.');
    } finally {
      setTraining(false);
    }
  };

  if (loading) return <LoadingState label="Loading RFM clusters..." />;
  const profiles = data?.predictions?.segment_profiles || [];
  const elbow = data?.champion_model?.extra_payload?.elbow_curve || [];

  return (
    <div className="space-y-6">
      <SyntheticNoticeBanner visible={Boolean(data?.is_synthetic)} />
      {error && <ErrorBanner message={error} onRetry={loadData} />}

      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label htmlFor="seg-k" className="block text-[11px] text-slate-500 mb-1">Cluster Count (k)</label>
            <select id="seg-k" value={nClusters} onChange={(e) => setNClusters(e.target.value)} className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs">
              <option value="auto">Auto (Best Silhouette)</option>
              <option value="3">3 Clusters</option>
              <option value="4">4 Clusters</option>
              <option value="5">5 Clusters</option>
              <option value="6">6 Clusters</option>
            </select>
          </div>
          <button
            type="button"
            disabled={!canTrain || training}
            onClick={handleTrain}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold"
          >
            <Play className="w-4 h-4" />
            {training ? 'Clustering...' : 'Run RFM + K-Means'}
          </button>
        </div>
      </div>

      {!data?.has_predictions ? (
        <EmptyState title="No customer segments computed" description="Load retail transactions and run RFM clustering." />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <KpiCard title="Customers Segmented" value={(data.summary.total_customers || 0).toLocaleString()} icon={<Users className="w-5 h-5" />} />
            <KpiCard title="Optimal Clusters (k)" value={String(data.summary.n_clusters ?? '—')} icon={<Layers className="w-5 h-5" />} />
            <KpiCard title="Silhouette Score" value={String(data.summary.silhouette_score ?? '—')} icon={<Sparkles className="w-5 h-5" />} />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <ChartCard title="Revenue by RFM Segment" subtitle="Cluster total monetary contribution">
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={profiles}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="segment_name" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar isAnimationActive={false} dataKey="total_revenue" name="Total Revenue ($)" fill="#2563eb" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard title="Elbow & Silhouette Optimization (k=3..6)" subtitle="Standardized log1p(Recency, Frequency, Monetary)">
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={elbow}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="k" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Line isAnimationActive={false} type="monotone" dataKey="silhouette_score" name="Silhouette Score" stroke="#0d9488" strokeWidth={2.5} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {profiles.map((s) => (
              <div key={s.cluster_id} className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm">
                <div className="flex items-center justify-between gap-2 mb-2">
                  <h4 className="text-sm font-bold">{s.segment_name}</h4>
                  <StatusBadge label={`${s.customer_count} accounts (${s.revenue_share_pct}% rev)`} variant="teal" />
                </div>
                <p className="text-xs text-slate-500 mb-3">{s.description}</p>
                <div className="grid grid-cols-3 gap-2 text-center p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 text-xs mb-3">
                  <div><span className="block text-[10px] text-slate-400">Avg Recency</span><strong>{s.avg_recency_days}d</strong></div>
                  <div><span className="block text-[10px] text-slate-400">Avg Orders</span><strong>{s.avg_frequency}</strong></div>
                  <div><span className="block text-[10px] text-slate-400">Avg Spend</span><strong>${s.avg_monetary.toLocaleString()}</strong></div>
                </div>
                <p className="text-xs text-blue-700 dark:text-blue-300 bg-blue-50/70 dark:bg-blue-950/40 rounded-lg p-2.5">
                  <strong>Action:</strong> {s.recommended_action}
                </p>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
};
