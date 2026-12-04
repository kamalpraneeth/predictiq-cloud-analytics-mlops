import React, { useCallback, useEffect, useState } from 'react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiRequest } from '../api/client';
import {
  ChartCard,
  EmptyState,
  ErrorBanner,
  LoadingState,
  StatusBadge,
  SyntheticNoticeBanner,
} from '../components/ui/Primitives';

interface CustomerAnalyticsData {
  filter_options: { regions: string[]; customer_segments: string[]; subscription_types: string[] };
  has_synthetic_data: boolean;
  top_customers: Array<{ customer_id: string; region: string; lifetime_revenue: number; orders: number; avg_order_value: number }>;
  cohort_retention: Array<{ cohort_ym: number; activity_ym: number; active_customers: number; cohort_size: number; retention_pct: number }>;
  subscription_tier_churn: Array<{ plan_tier: string; customers: number; churn_rate_pct: number; avg_mrr: number }>;
  statistical_eda: {
    group_tests?: Array<{
      feature: string;
      mean_class_0: number;
      mean_class_1: number;
      p_value: number;
      significant_alpha_05: boolean;
    }>;
  };
}

export const CustomerAnalyticsPage: React.FC = () => {
  const [data, setData] = useState<CustomerAnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [region, setRegion] = useState('All');

  const loadCustomers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = region !== 'All' ? `?region=${encodeURIComponent(region)}` : '';
      setData(await apiRequest<CustomerAnalyticsData>(`/analytics/customers${qs}`));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed loading customer analytics.');
    } finally {
      setLoading(false);
    }
  }, [region]);

  useEffect(() => {
    loadCustomers();
  }, [loadCustomers]);

  if (loading && !data) return <LoadingState />;
  if (error && !data) return <ErrorBanner message={error} onRetry={loadCustomers} />;
  if (!data) return null;

  return (
    <div className="space-y-6">
      <SyntheticNoticeBanner visible={data.has_synthetic_data} />

      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 flex gap-4 items-end">
        <div>
          <label htmlFor="ca-reg" className="block text-[11px] text-slate-500 mb-1">Region</label>
          <select id="ca-reg" value={region} onChange={(e) => setRegion(e.target.value)} className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs">
            <option value="All">All Regions</option>
            {data.filter_options.regions.map((r) => <option key={r} value={r}>{r}</option>)}
          </select>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard title="Subscription Plan Churn Rate (%)" subtitle="Historical churn rate by plan tier">
          {data.subscription_tier_churn.length === 0 ? (
            <EmptyState title="No subscription telemetry" description="Load customer churn data to view tier breakdown." />
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.subscription_tier_churn}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="plan_tier" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar isAnimationActive={false} dataKey="churn_rate_pct" name="Churn Rate (%)" fill="#e11d48" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartCard>

        <ChartCard title="Statistical EDA: Retained vs Churned (Mann-Whitney U)" subtitle="SciPy two-sided hypothesis tests across churn drivers">
          {(data.statistical_eda?.group_tests || []).length === 0 ? (
            <EmptyState title="No EDA stats" description="Load customer churn dataset first." />
          ) : (
            <div className="overflow-x-auto max-h-64">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                    <th className="py-2 pr-3">Feature</th>
                    <th className="py-2 pr-3 text-right">Retained Mean</th>
                    <th className="py-2 pr-3 text-right">Churned Mean</th>
                    <th className="py-2 pr-3 text-right">p-value</th>
                    <th className="py-2">Significant</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {data.statistical_eda.group_tests!.map((t) => (
                    <tr key={t.feature}>
                      <td className="py-2 pr-3 font-mono">{t.feature}</td>
                      <td className="py-2 pr-3 text-right">{t.mean_class_0}</td>
                      <td className="py-2 pr-3 text-right">{t.mean_class_1}</td>
                      <td className="py-2 pr-3 text-right font-mono">{t.p_value}</td>
                      <td className="py-2">
                        <StatusBadge label={t.significant_alpha_05 ? 'p < 0.05' : 'n.s.'} variant={t.significant_alpha_05 ? 'teal' : 'default'} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </ChartCard>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard title="Top Enterprise Customers (LTV)" subtitle="Star schema fact_sales aggregation">
          <div className="overflow-x-auto max-h-72">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                  <th className="py-2 pr-3">Customer</th>
                  <th className="py-2 pr-3">Region</th>
                  <th className="py-2 pr-3 text-right">Orders</th>
                  <th className="py-2 text-right">Lifetime Revenue</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.top_customers.map((c) => (
                  <tr key={`${c.customer_id}-${c.region}`}>
                    <td className="py-2 pr-3 font-mono font-semibold">{c.customer_id}</td>
                    <td className="py-2 pr-3">{c.region}</td>
                    <td className="py-2 pr-3 text-right">{c.orders}</td>
                    <td className="py-2 text-right font-semibold">${c.lifetime_revenue.toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </ChartCard>

        <ChartCard title="Monthly Cohort Retention (SQL CTE + Window)" subtitle="Percentage of acquisition cohort active by month">
          <div className="overflow-x-auto max-h-72">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                  <th className="py-2 pr-3">Cohort YM</th>
                  <th className="py-2 pr-3">Activity YM</th>
                  <th className="py-2 pr-3 text-right">Active / Size</th>
                  <th className="py-2 text-right">Retention %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.cohort_retention.slice(0, 20).map((c, i) => (
                  <tr key={i}>
                    <td className="py-2 pr-3 font-mono">{c.cohort_ym}</td>
                    <td className="py-2 pr-3 font-mono">{c.activity_ym}</td>
                    <td className="py-2 pr-3 text-right">{c.active_customers} / {c.cohort_size}</td>
                    <td className="py-2 text-right font-semibold text-teal-600 dark:text-teal-400">{c.retention_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </ChartCard>
      </div>
    </div>
  );
};
