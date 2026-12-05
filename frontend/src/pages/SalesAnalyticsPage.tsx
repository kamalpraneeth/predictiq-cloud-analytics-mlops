import React, { useCallback, useEffect, useState } from 'react';
import { BarChart3, DollarSign, Package, Percent } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiRequest } from '../api/client';
import {
  ChartCard,
  EmptyState,
  ErrorBanner,
  KpiCard,
  LoadingState,
  SyntheticNoticeBanner,
} from '../components/ui/Primitives';

interface SalesAnalyticsData {
  filter_options: { categories: string[]; regions: string[]; products: string[] };
  has_synthetic_data: boolean;
  summary: {
    total_revenue?: number;
    total_profit?: number | null;
    profit_margin_pct?: number | null;
    avg_discount_pct?: number;
    total_units?: number;
    completed_mom_growth_pct?: number | null;
    yoy_growth_pct?: number | null;
    latest_completed_month?: string | null;
    prior_completed_month?: string | null;
    reporting_cutoff_date?: string | null;
    completed_through_date?: string | null;
    partial_month?: {
      month: string;
      active_days: number;
      cutoff_day?: number;
      revenue: number;
      vs_latest_completed_pct: number | null;
    } | null;
  };
  daily_series: Array<{ date: string; revenue: number; profit: number; rolling_7d_revenue: number }>;
  quarterly_trends: Array<{ quarter: string; revenue: number; profit: number; orders: number }>;
  yoy_comparison: Array<{ month: number; previous_year: number; previous_revenue: number; current_year: number; current_revenue: number }>;
  payment_method_mix: Array<{ payment_method: string; revenue: number; orders: number }>;
  category_margins: Array<{ category: string; revenue: number; profit: number; margin_pct: number }>;
  warehouse_sql_reports: Record<string, { title: string; rows: Array<Record<string, unknown>> }>;
}

const COLORS = ['#2563eb', '#0d9488', '#0284c7', '#475569'];

export const SalesAnalyticsPage: React.FC = () => {
  const [data, setData] = useState<SalesAnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [region, setRegion] = useState('All');
  const [category, setCategory] = useState('All');

  const fetchSales = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const p = new URLSearchParams();
      if (region !== 'All') p.set('region', region);
      if (category !== 'All') p.set('category', category);
      const qs = p.toString();
      setData(await apiRequest<SalesAnalyticsData>(`/analytics/sales${qs ? `?${qs}` : ''}`));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed loading sales analytics.');
    } finally {
      setLoading(false);
    }
  }, [region, category]);

  useEffect(() => {
    fetchSales();
  }, [fetchSales]);

  if (loading && !data) return <LoadingState />;
  if (error && !data) return <ErrorBanner message={error} onRetry={fetchSales} />;
  if (!data) return null;

  const regSqlRows = data.warehouse_sql_reports?.regional_product_ranking?.rows || [];

  return (
    <div className="space-y-6">
      <SyntheticNoticeBanner visible={data.has_synthetic_data} />

      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 flex flex-wrap gap-4 items-end">
        <div>
          <label htmlFor="sa-reg" className="block text-[11px] text-slate-500 mb-1">Region</label>
          <select id="sa-reg" value={region} onChange={(e) => setRegion(e.target.value)} className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs">
            <option value="All">All Regions</option>
            {data.filter_options.regions.map((r) => <option key={r} value={r}>{r}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="sa-cat" className="block text-[11px] text-slate-500 mb-1">Category</label>
          <select id="sa-cat" value={category} onChange={(e) => setCategory(e.target.value)} className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs">
            <option value="All">All Categories</option>
            {data.filter_options.categories.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Revenue"
          value={`$${(data.summary.total_revenue || 0).toLocaleString()}`}
          delta={
            data.summary.completed_mom_growth_pct != null
              ? `${data.summary.completed_mom_growth_pct >= 0 ? '+' : ''}${data.summary.completed_mom_growth_pct}% MoM`
              : undefined
          }
          deltaPositive={
            data.summary.completed_mom_growth_pct != null ? data.summary.completed_mom_growth_pct >= 0 : undefined
          }
          subtitle={
            [
              data.summary.yoy_growth_pct != null
                ? `YoY (${data.summary.latest_completed_month}): ${data.summary.yoy_growth_pct >= 0 ? '+' : ''}${data.summary.yoy_growth_pct}%`
                : null,
              data.summary.partial_month
                ? `${data.summary.partial_month.month} MTD (cutoff ${data.summary.reporting_cutoff_date || `${data.summary.partial_month.active_days}d`}): $${data.summary.partial_month.revenue.toLocaleString()}`
                : data.summary.reporting_cutoff_date
                  ? `Cutoff ${data.summary.reporting_cutoff_date}`
                  : null,
            ]
              .filter(Boolean)
              .join(' · ') || undefined
          }
          icon={<DollarSign className="w-5 h-5" />}
        />
        <KpiCard title="Net Profit" value={data.summary.total_profit != null ? `$${data.summary.total_profit.toLocaleString()}` : 'Unavailable'} icon={<BarChart3 className="w-5 h-5" />} />
        <KpiCard title="Profit Margin" value={data.summary.profit_margin_pct != null ? `${data.summary.profit_margin_pct}%` : 'Unavailable'} subtitle={`Avg discount ${data.summary.avg_discount_pct ?? 0}%`} icon={<Percent className="w-5 h-5" />} />
        <KpiCard title="Units Sold" value={(data.summary.total_units || 0).toLocaleString()} icon={<Package className="w-5 h-5" />} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <ChartCard title="Daily Revenue & 7-Day Moving Avg" subtitle="Trailing 90 transaction days" className="lg:col-span-2">
          {data.daily_series.length === 0 ? (
            <EmptyState title="No sales series" description="Load retail data first." />
          ) : (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={data.daily_series}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                  <YAxis tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Bar isAnimationActive={false} dataKey="revenue" name="Daily Revenue" fill="#3b82f6" opacity={0.6} />
                  <Line isAnimationActive={false} type="monotone" dataKey="rolling_7d_revenue" name="7d Moving Avg" stroke="#0d9488" dot={false} strokeWidth={2.5} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartCard>

        <ChartCard title="Payment Channel Mix" subtitle="Revenue by payment method">
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie isAnimationActive={false} data={data.payment_method_mix} dataKey="revenue" nameKey="payment_method" cx="50%" cy="50%" outerRadius={80} label={({ payment_method }) => payment_method}>
                  {data.payment_method_mix.map((e, i) => <Cell key={e.payment_method} fill={COLORS[i % COLORS.length]} />)}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard title="Quarterly Revenue & Profit" subtitle="Star-schema dim_date quarterly aggregation">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.quarterly_trends}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                <XAxis dataKey="quarter" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar isAnimationActive={false} dataKey="revenue" name="Revenue ($)" fill="#2563eb" />
                <Bar isAnimationActive={false} dataKey="profit" name="Profit ($)" fill="#0d9488" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard title="SQL Star Schema Report: Regional Ranking" subtitle="Generated via CTE + Window RANK() + HAVING">
          <div className="overflow-x-auto max-h-64">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                  <th className="py-2 pr-3">Region</th>
                  <th className="py-2 pr-3">Category</th>
                  <th className="py-2 pr-3 text-right">Rank</th>
                  <th className="py-2 pr-3 text-right">Margin %</th>
                  <th className="py-2 text-right">Revenue</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {regSqlRows.map((r, i) => (
                  <tr key={i}>
                    <td className="py-2 pr-3">{String(r.region_name)}</td>
                    <td className="py-2 pr-3">{String(r.category)}</td>
                    <td className="py-2 pr-3 text-right font-mono">#{String(r.region_category_rank)}</td>
                    <td className="py-2 pr-3 text-right">{String(r.profit_margin_pct)}%</td>
                    <td className="py-2 text-right font-semibold">${Number(r.total_revenue).toLocaleString()}</td>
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
