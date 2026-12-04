import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, Play, Sparkles, UserMinus, Users } from 'lucide-react';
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

interface ChurnLatest {
  has_predictions: boolean;
  is_synthetic: boolean;
  summary: {
    champion_algorithm?: string;
    total_customers?: number;
    high_risk_count?: number;
    avg_churn_probability?: number;
    revenue_at_risk_monthly?: number;
  };
  predictions: {
    high_risk_customers?: Array<{
      customer_id: string;
      contract_type: string;
      plan_tier: string;
      monthly_charges: number;
      predicted_churn_prob: number;
      risk_tier: string;
      recommended_action: string;
      top_shap_drivers?: Array<{ feature: string; shap_value: number }>;
    }>;
  };
  champion_model?: {
    algorithm: string;
    metrics: Record<string, number>;
    feature_importance?: {
      features?: Array<{ feature: string; importance: number; shap_mean_abs?: number }>;
      shap_method?: string;
      assumptions?: string[];
      limitations?: string[];
    };
    extra_payload?: {
      confusion_matrix?: number[][];
      roc_curve?: Array<{ fpr: number; tpr: number }>;
      pr_curve?: Array<{ recall: number; precision: number }>;
    };
  } | null;
  compared_models: Array<{
    id: number;
    algorithm: string;
    is_champion: boolean;
    metrics: Record<string, number>;
  }>;
}

export const ChurnPredictionPage: React.FC = () => {
  const { user } = useAuth();
  const canTrain = user?.role === 'admin' || user?.role === 'analyst';

  const [data, setData] = useState<ChurnLatest | null>(null);
  const [highThresh, setHighThresh] = useState(0.65);
  const [loading, setLoading] = useState(true);
  const [training, setTraining] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [simForm, setSimForm] = useState({
    contract_type: 'Month-to-Month',
    tenure_months: 6,
    monthly_charges: 185,
    support_tickets: 5,
    login_frequency_30d: 4,
    payment_delay_days: 12,
    auto_pay: false,
  });
  const [simResult, setSimResult] = useState<{
    algorithm: string;
    churn_probability_pct: number;
    risk_tier: string;
    top_shap_drivers: Array<{ feature: string; shap_value: number }>;
  } | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await apiRequest<ChurnLatest>('/predictions/latest/churn_prediction'));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed loading churn telemetry.');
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
          task_type: 'churn_prediction',
          high_risk_threshold: highThresh,
          run_async: false,
        }),
      });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Churn training failed.');
    } finally {
      setTraining(false);
    }
  };

  const handlePredictSingle = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      setSimResult(
        await apiRequest('/predictions/churn/single', {
          method: 'POST',
          body: JSON.stringify(simForm),
        })
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Single prediction failed.');
    }
  };

  if (loading) return <LoadingState label="Loading churn models & SHAP telemetry..." />;

  const cm = data?.champion_model?.extra_payload?.confusion_matrix;
  const roc = data?.champion_model?.extra_payload?.roc_curve || [];
  const pr = data?.champion_model?.extra_payload?.pr_curve || [];

  return (
    <div className="space-y-6">
      <SyntheticNoticeBanner visible={Boolean(data?.is_synthetic)} />
      {error && <ErrorBanner message={error} onRetry={loadData} />}

      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label htmlFor="ch-thresh" className="block text-[11px] text-slate-500 mb-1">High-Risk Cutoff</label>
            <input
              id="ch-thresh"
              type="number"
              min={0.4}
              max={0.9}
              step={0.05}
              value={highThresh}
              onChange={(e) => setHighThresh(Number(e.target.value))}
              className="w-24 px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
            />
          </div>
          <button
            type="button"
            disabled={!canTrain || training}
            onClick={handleTrain}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold"
          >
            <Play className="w-4 h-4" />
            {training ? 'Training & Tuning...' : 'Train & Score Churn Models'}
          </button>
        </div>
        <span className="text-[11px] text-slate-500">
          LogReg vs Random Forest vs XGBoost · Train-only ColumnTransformer · Validation threshold tuning
        </span>
      </div>

      {!data?.has_predictions ? (
        <EmptyState title="No churn predictions generated" description="Load customer churn data and click Train & Score Churn Models." />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <KpiCard title="High-Risk Accounts" value={String(data.summary.high_risk_count ?? 0)} subtitle={`${data.summary.total_customers ?? 0} customers`} icon={<AlertTriangle className="w-5 h-5" />} />
            <KpiCard title="MRR at Risk" value={`$${(data.summary.revenue_at_risk_monthly || 0).toLocaleString()}`} subtitle="High-risk monthly recurring revenue" icon={<UserMinus className="w-5 h-5" />} />
            <KpiCard title="Avg Churn Risk" value={`${data.summary.avg_churn_probability ?? 0}%`} subtitle={data.summary.champion_algorithm} icon={<Users className="w-5 h-5" />} />
            <KpiCard title="ROC-AUC / PR-AUC" value={`${data.champion_model?.metrics?.roc_auc ?? '—'} / ${data.champion_model?.metrics?.pr_auc ?? '—'}`} subtitle={`F1: ${data.champion_model?.metrics?.f1_score ?? '—'}`} icon={<Sparkles className="w-5 h-5" />} />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <ChartCard title="ROC & Precision-Recall Curves (Plotly)" subtitle="Evaluated on holdout test split" className="lg:col-span-2">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <PlotlyChart
                  height={250}
                  data={[
                    {
                      x: roc.map((p) => p.fpr),
                      y: roc.map((p) => p.tpr),
                      type: 'scatter',
                      mode: 'lines',
                      name: 'ROC Curve',
                      line: { color: '#2563eb', width: 2.5 },
                    },
                    {
                      x: [0, 1],
                      y: [0, 1],
                      type: 'scatter',
                      mode: 'lines',
                      name: 'Random',
                      line: { color: '#94a3b8', dash: 'dot' },
                    },
                  ]}
                  layout={{ xaxis: { title: 'False Positive Rate' }, yaxis: { title: 'True Positive Rate' } }}
                />
                <PlotlyChart
                  height={250}
                  data={[
                    {
                      x: pr.map((p) => p.recall),
                      y: pr.map((p) => p.precision),
                      type: 'scatter',
                      mode: 'lines',
                      name: 'PR Curve',
                      line: { color: '#0d9488', width: 2.5 },
                    },
                  ]}
                  layout={{ xaxis: { title: 'Recall' }, yaxis: { title: 'Precision' } }}
                />
              </div>
            </ChartCard>

            <ChartCard title="Confusion Matrix" subtitle="Holdout test counts">
              {cm && cm.length === 2 ? (
                <div className="grid grid-cols-2 gap-3 pt-4">
                  <div className="p-4 rounded-xl bg-teal-50 dark:bg-teal-950/40 border border-teal-200 dark:border-teal-800 text-center">
                    <p className="text-[11px] text-teal-700 dark:text-teal-300">True Retained</p>
                    <p className="text-2xl font-bold mt-1">{cm[0][0]}</p>
                  </div>
                  <div className="p-4 rounded-xl bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 text-center">
                    <p className="text-[11px] text-amber-700 dark:text-amber-300">False Positive</p>
                    <p className="text-2xl font-bold mt-1">{cm[0][1]}</p>
                  </div>
                  <div className="p-4 rounded-xl bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-center">
                    <p className="text-[11px] text-rose-700 dark:text-rose-300">False Negative</p>
                    <p className="text-2xl font-bold mt-1">{cm[1][0]}</p>
                  </div>
                  <div className="p-4 rounded-xl bg-blue-50 dark:bg-blue-950/40 border border-blue-200 dark:border-blue-800 text-center">
                    <p className="text-[11px] text-blue-700 dark:text-blue-300">True Churned</p>
                    <p className="text-2xl font-bold mt-1">{cm[1][1]}</p>
                  </div>
                </div>
              ) : (
                <EmptyState title="No matrix" description="Train churn models first." />
              )}
            </ChartCard>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <ChartCard title="SHAP Global Feature Importance" subtitle={data.champion_model?.feature_importance?.shap_method}>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.champion_model?.feature_importance?.features?.slice(0, 8) || []} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis type="number" tick={{ fontSize: 10 }} />
                    <YAxis type="category" dataKey="feature" width={145} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar isAnimationActive={false} dataKey="importance" name="SHAP Share" fill="#2563eb" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard title="Real-Time Individual Churn Predictor" subtitle="Scores single profile via champion pipeline + local SHAP">
              <form onSubmit={handlePredictSingle} className="grid grid-cols-2 sm:grid-cols-3 gap-3 items-end">
                <div>
                  <label className="block text-[11px] text-slate-500 mb-1">Contract</label>
                  <select value={simForm.contract_type} onChange={(e) => setSimForm({ ...simForm, contract_type: e.target.value })} className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs">
                    <option>Month-to-Month</option>
                    <option>One Year</option>
                    <option>Two Year</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] text-slate-500 mb-1">Tenure (mo)</label>
                  <input type="number" min={1} value={simForm.tenure_months} onChange={(e) => setSimForm({ ...simForm, tenure_months: Number(e.target.value) })} className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs" />
                </div>
                <div>
                  <label className="block text-[11px] text-slate-500 mb-1">Monthly ($)</label>
                  <input type="number" min={10} value={simForm.monthly_charges} onChange={(e) => setSimForm({ ...simForm, monthly_charges: Number(e.target.value) })} className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs" />
                </div>
                <div>
                  <label className="block text-[11px] text-slate-500 mb-1">Support Tickets</label>
                  <input type="number" min={0} value={simForm.support_tickets} onChange={(e) => setSimForm({ ...simForm, support_tickets: Number(e.target.value) })} className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs" />
                </div>
                <div>
                  <label className="block text-[11px] text-slate-500 mb-1">Delay (days)</label>
                  <input type="number" min={0} value={simForm.payment_delay_days} onChange={(e) => setSimForm({ ...simForm, payment_delay_days: Number(e.target.value) })} className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs" />
                </div>
                <button type="submit" className="px-3 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold">
                  Predict Risk
                </button>
              </form>
              {simResult && (
                <div className="mt-4 p-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 text-xs space-y-2">
                  <div className="flex items-center justify-between">
                    <span>Probability ({simResult.algorithm}): <strong>{simResult.churn_probability_pct}%</strong></span>
                    <StatusBadge label={`${simResult.risk_tier} Risk`} variant={simResult.risk_tier === 'High' ? 'danger' : simResult.risk_tier === 'Medium' ? 'warning' : 'success'} />
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {simResult.top_shap_drivers.map((d) => (
                      <StatusBadge key={d.feature} label={`${d.feature}: ${d.shap_value >= 0 ? '+' : ''}${d.shap_value}`} variant={d.shap_value >= 0 ? 'danger' : 'teal'} />
                    ))}
                  </div>
                </div>
              )}
            </ChartCard>
          </div>

          <ChartCard title="High-Risk Customers & Recommended Retention Actions" subtitle="Top accounts ordered by predicted churn probability">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                    <th className="py-2 pr-3">Customer</th>
                    <th className="py-2 pr-3">Contract / Tier</th>
                    <th className="py-2 pr-3 text-right">MRR</th>
                    <th className="py-2 pr-3 text-right">Prob</th>
                    <th className="py-2 pr-3">Tier</th>
                    <th className="py-2">Recommended Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {(data.predictions.high_risk_customers || []).slice(0, 12).map((c) => (
                    <tr key={c.customer_id}>
                      <td className="py-2 pr-3 font-mono font-semibold">{c.customer_id}</td>
                      <td className="py-2 pr-3">{c.contract_type} · {c.plan_tier}</td>
                      <td className="py-2 pr-3 text-right">${c.monthly_charges}</td>
                      <td className="py-2 pr-3 text-right font-semibold">{(c.predicted_churn_prob * 100).toFixed(1)}%</td>
                      <td className="py-2 pr-3">
                        <StatusBadge label={c.risk_tier} variant={c.risk_tier === 'High' ? 'danger' : 'warning'} />
                      </td>
                      <td className="py-2 text-slate-600 dark:text-slate-300">{c.recommended_action}</td>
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
