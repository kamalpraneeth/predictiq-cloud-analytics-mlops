import React, { useCallback, useEffect, useState } from 'react';
import { Calendar, DollarSign, Play, TrendingUp } from 'lucide-react';
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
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

interface ForecastLatest {
  has_predictions: boolean;
  is_synthetic: boolean;
  summary: {
    champion_algorithm?: string;
    horizon_days?: number;
    total_predicted_revenue?: number;
    avg_daily_predicted?: number;
    empirical_interval_coverage_pct?: number;
    calibration_sample_days?: number;
    interval_calibrated?: boolean;
    interval_is_approximate?: boolean;
    calibration_status?: string;
    confidence_interval_method?: string;
  };
  predictions: {
    recent_actuals?: Array<{ date: string; actual_revenue: number }>;
    future_forecast?: Array<{ date: string; predicted_revenue: number; lower_bound: number; upper_bound: number }>;
  };
  champion_model?: {
    metrics: Record<string, number | null>;
    feature_importance?: {
      features?: Array<{ feature: string; importance: number }>;
      shap_method?: string;
    };
    extra_payload?: { validation_series?: Array<{ date: string; actual: number; predicted: number }> };
  } | null;
  compared_models: Array<{
    id: number;
    algorithm: string;
    is_champion: boolean;
    metrics: Record<string, number | null>;
  }>;
}

export const SalesForecastingPage: React.FC = () => {
  const { user } = useAuth();
  const canTrain = user?.role === 'admin' || user?.role === 'analyst';

  const [data, setData] = useState<ForecastLatest | null>(null);
  const [horizonDays, setHorizonDays] = useState(30);
  const [loading, setLoading] = useState(true);
  const [training, setTraining] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await apiRequest<ForecastLatest>('/predictions/latest/sales_forecasting'));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed loading forecasts.');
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
        body: JSON.stringify({ task_type: 'sales_forecasting', horizon_days: horizonDays, run_async: false }),
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Forecasting failed.');
    } finally {
      setTraining(false);
    }
  };

  if (loading) return <LoadingState label="Loading forecasting models..." />;

  const combined = [
    ...(data?.predictions?.recent_actuals || []).map((a) => ({
      date: a.date,
      actual_revenue: a.actual_revenue,
      predicted_revenue: null as number | null,
      upper_bound: null as number | null,
    })),
    ...(data?.predictions?.future_forecast || []).map((f) => ({
      date: f.date,
      actual_revenue: null as number | null,
      predicted_revenue: f.predicted_revenue,
      upper_bound: f.upper_bound,
    })),
  ];

  return (
    <div className="space-y-6">
      <SyntheticNoticeBanner visible={Boolean(data?.is_synthetic)} />
      {error && <ErrorBanner message={error} onRetry={loadData} />}

      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label htmlFor="fc-h" className="block text-[11px] text-slate-500 mb-1">Horizon (Days)</label>
            <select id="fc-h" value={horizonDays} onChange={(e) => setHorizonDays(Number(e.target.value))} className="px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs">
              <option value={14}>14 Days</option>
              <option value={30}>30 Days</option>
              <option value={60}>60 Days</option>
            </select>
          </div>
          <button
            type="button"
            disabled={!canTrain || training}
            onClick={handleTrain}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold"
          >
            <Play className="w-4 h-4" />
            {training ? 'Training 5 Forecasters...' : 'Train & Generate Forecast'}
          </button>
        </div>
        <span className="text-[11px] text-slate-500">
          Seasonal Naive, Moving Average, Ridge, Random Forest & XGBoost · Walk-forward validation
        </span>
      </div>

      {!data?.has_predictions ? (
        <EmptyState title="No sales forecasts available" description="Ensure retail sales data is loaded and run forecasting above." />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <KpiCard title="Projected Revenue" value={`$${(data.summary.total_predicted_revenue || 0).toLocaleString()}`} subtitle={`${data.summary.horizon_days || 30}-day sum`} icon={<DollarSign className="w-5 h-5" />} />
            <KpiCard title="Avg Daily Forecast" value={`$${(data.summary.avg_daily_predicted || 0).toLocaleString()}`} subtitle={data.summary.champion_algorithm} icon={<TrendingUp className="w-5 h-5" />} />
            <KpiCard title="Test RMSE / MAE" value={`${data.champion_model?.metrics?.rmse ?? '—'} / ${data.champion_model?.metrics?.mae ?? '—'}`} subtitle={`Walk-forward RMSE: ${data.champion_model?.metrics?.walk_forward_rmse ?? '—'}`} icon={<Calendar className="w-5 h-5" />} />
            <KpiCard title="WAPE / R²" value={`${data.champion_model?.metrics?.wape ?? '—'}%`} subtitle={`R²: ${data.champion_model?.metrics?.r2 ?? '—'}`} icon={<TrendingUp className="w-5 h-5" />} />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 rounded-xl border border-amber-200 dark:border-amber-900/50 bg-amber-50/70 dark:bg-amber-950/20 text-xs text-amber-800 dark:text-amber-200">
            <span>
              <strong>Interval Calibration Audit:</strong>{' '}
              {data.summary.empirical_interval_coverage_pct != null
                ? `1-step holdout 95% coverage = ${data.summary.empirical_interval_coverage_pct}% (${data.summary.calibration_sample_days ?? 0} test days).`
                : 'Normal-approximation residual bounds.'}{' '}
              {data.summary.interval_is_approximate !== false &&
                'Multi-step recursive horizons use approximate normal residual bounds (uncalibrated for compounding horizon error).'}
            </span>
            <StatusBadge
              label={data.summary.interval_is_approximate === false ? 'Empirically Calibrated' : 'Approximate 95% CI'}
              variant={data.summary.interval_is_approximate === false ? 'success' : 'warning'}
            />
          </div>

          <ChartCard
            title="Historical Revenue & Recursive Multi-Step Forecast (Approximate 95% CI)"
            subtitle={
              data.summary.confidence_interval_method ||
              'Approximate 95% normal-approximation residual interval: pred +/- 1.96 * test_RMSE * sqrt(1 + 0.02 * h), floored at 0'
            }
          >
            <div className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={combined}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Area isAnimationActive={false} type="monotone" dataKey="upper_bound" name="95% CI Upper" stroke="none" fill="#2563eb" fillOpacity={0.14} />
                  <Line isAnimationActive={false} type="monotone" dataKey="actual_revenue" name="Actual" stroke="#0d9488" strokeWidth={2} dot={false} />
                  <Line isAnimationActive={false} type="monotone" dataKey="predicted_revenue" name="Predicted" stroke="#2563eb" strokeWidth={2.5} dot={false} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </ChartCard>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <ChartCard title="Chronological Test Validation" subtitle="Holdout actual vs predicted">
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={data.champion_model?.extra_payload?.validation_series || []}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Line isAnimationActive={false} type="monotone" dataKey="actual" name="Actual" stroke="#0d9488" strokeWidth={2} dot={false} />
                    <Line isAnimationActive={false} type="monotone" dataKey="predicted" name="Predicted" stroke="#f59e0b" strokeWidth={2} dot={false} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard title="SHAP Predictor Importance" subtitle={data.champion_model?.feature_importance?.shap_method}>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.champion_model?.feature_importance?.features?.slice(0, 8) || []} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis type="number" tick={{ fontSize: 10 }} />
                    <YAxis type="category" dataKey="feature" width={120} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar isAnimationActive={false} dataKey="importance" name="Importance" fill="#2563eb" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>
          </div>

          <ChartCard title="Five-Model Forecasting Benchmark" subtitle="Baselines vs Ridge vs Tree Ensembles">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                    <th className="py-2 pr-3">Algorithm</th>
                    <th className="py-2 pr-3 text-right">MAE</th>
                    <th className="py-2 pr-3 text-right">RMSE</th>
                    <th className="py-2 pr-3 text-right">Walk-Forward RMSE</th>
                    <th className="py-2 pr-3 text-right">WAPE %</th>
                    <th className="py-2 pr-3 text-right">MAPE %</th>
                    <th className="py-2 pr-3 text-right">R²</th>
                    <th className="py-2">Role</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {data.compared_models.map((m) => (
                    <tr key={m.id}>
                      <td className="py-2.5 pr-3 font-semibold">{m.algorithm}</td>
                      <td className="py-2.5 pr-3 text-right">{m.metrics?.mae ?? '—'}</td>
                      <td className="py-2.5 pr-3 text-right font-semibold">{m.metrics?.rmse ?? '—'}</td>
                      <td className="py-2.5 pr-3 text-right">{m.metrics?.walk_forward_rmse ?? '—'}</td>
                      <td className="py-2.5 pr-3 text-right">{m.metrics?.wape ?? '—'}%</td>
                      <td className="py-2.5 pr-3 text-right">{m.metrics?.mape != null ? `${m.metrics.mape}%` : 'N/A'}</td>
                      <td className="py-2.5 pr-3 text-right">{m.metrics?.r2 ?? '—'}</td>
                      <td className="py-2.5">
                        <StatusBadge label={m.is_champion ? 'Champion' : 'Candidate'} variant={m.is_champion ? 'success' : 'default'} />
                      </td>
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
