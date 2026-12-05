import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Cpu,
  DollarSign,
  Filter,
  Percent,
  Repeat,
  ShieldCheck,
  ShoppingCart,
  TrendingUp,
  UserMinus,
  Users,
  Wallet,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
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
  StatusBadge,
  SyntheticNoticeBanner,
} from '../components/ui/Primitives';
import type { ActivityLog } from '../types';

interface ExecutiveResponse {
  filter_options: {
    categories: string[];
    products: string[];
    regions: string[];
    customer_segments: string[];
    subscription_types: string[];
  };
  has_synthetic_data: boolean;
  kpis: {
    total_revenue: number;
    total_profit: number | null;
    profit_margin_pct: number | null;
    total_orders: number;
    total_customers: number;
    registered_customers_count?: number;
    repeat_buyers_count?: number;
    average_order_value: number;
    revenue_growth_pct: number;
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
    growth_basis?: string;
    customer_churn_rate_pct: number | null;
    customer_retention_rate_pct: number | null;
    repeat_customer_rate_pct: number;
    repeat_rate_all_registered_pct?: number;
    high_risk_customers_count: number;
    predicted_future_revenue_30d: number | null;
    champion_model_summary: {
      task_type: string;
      algorithm: string;
      metric_name: string;
      metric_value: number | null;
    } | null;
  };
  monthly_sales_trends: Array<{ month: string; revenue: number; profit: number; orders: number }>;
  revenue_by_category: Array<{ category: string; revenue: number; profit: number; orders: number }>;
  revenue_by_region: Array<{ region: string; revenue: number; profit: number; orders: number }>;
  top_products: Array<{
    product: string;
    category: string;
    revenue: number;
    units_sold: number;
    profit: number;
  }>;
  recent_activities: ActivityLog[];
}

const fmtUsd = (v: number | null | undefined) =>
  v == null
    ? 'Unavailable'
    : new Intl.NumberFormat('en-US', {
        style: 'currency',
        currency: 'USD',
        maximumFractionDigits: 0,
      }).format(v);

export const ExecutiveDashboardPage: React.FC = () => {
  const [data, setData] = useState<ExecutiveResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [region, setRegion] = useState('All');
  const [category, setCategory] = useState('All');
  const [product, setProduct] = useState('All');
  const [segment, setSegment] = useState('All');
  const [subscription, setSubscription] = useState('All');

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const p = new URLSearchParams();
      if (startDate) p.set('start_date', startDate);
      if (endDate) p.set('end_date', endDate);
      if (region !== 'All') p.set('region', region);
      if (category !== 'All') p.set('category', category);
      if (product !== 'All') p.set('product', product);
      if (segment !== 'All') p.set('customer_segment', segment);
      if (subscription !== 'All') p.set('subscription_type', subscription);
      const qs = p.toString();
      const res = await apiRequest<ExecutiveResponse>(
        `/analytics/executive${qs ? `?${qs}` : ''}`
      );
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed loading executive overview.');
    } finally {
      setLoading(false);
    }
  }, [startDate, endDate, region, category, product, segment, subscription]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const resetFilters = () => {
    setStartDate('');
    setEndDate('');
    setRegion('All');
    setCategory('All');
    setProduct('All');
    setSegment('All');
    setSubscription('All');
  };

  if (loading && !data) return <LoadingState />;
  if (error && !data) return <ErrorBanner message={error} onRetry={fetchData} />;
  if (!data) return null;

  const { kpis, filter_options } = data;

  return (
    <div className="space-y-6">
      <SyntheticNoticeBanner visible={data.has_synthetic_data} />

      {/* Multi-Dimensional Filter Toolbar */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-sm grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-3 items-end">
        <div>
          <label htmlFor="ex-start" className="block text-[11px] font-medium text-slate-500 mb-1">
            Start Date
          </label>
          <input
            id="ex-start"
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
          />
        </div>
        <div>
          <label htmlFor="ex-end" className="block text-[11px] font-medium text-slate-500 mb-1">
            End Date
          </label>
          <input
            id="ex-end"
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
          />
        </div>
        <div>
          <label htmlFor="ex-reg" className="block text-[11px] font-medium text-slate-500 mb-1">
            Region
          </label>
          <select
            id="ex-reg"
            value={region}
            onChange={(e) => setRegion(e.target.value)}
            className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
          >
            <option value="All">All Regions</option>
            {filter_options.regions.map((r) => (
              <option key={r} value={r}>{r}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="ex-cat" className="block text-[11px] font-medium text-slate-500 mb-1">
            Category
          </label>
          <select
            id="ex-cat"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
          >
            <option value="All">All Categories</option>
            {filter_options.categories.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="ex-prod" className="block text-[11px] font-medium text-slate-500 mb-1">
            Product
          </label>
          <select
            id="ex-prod"
            value={product}
            onChange={(e) => setProduct(e.target.value)}
            className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
          >
            <option value="All">All Products</option>
            {filter_options.products.map((p) => (
              <option key={p} value={p}>{p}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="ex-seg" className="block text-[11px] font-medium text-slate-500 mb-1">
            Segment
          </label>
          <select
            id="ex-seg"
            value={segment}
            onChange={(e) => setSegment(e.target.value)}
            className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
          >
            <option value="All">All Segments</option>
            {filter_options.customer_segments.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="ex-sub" className="block text-[11px] font-medium text-slate-500 mb-1">
            Plan Tier
          </label>
          <select
            id="ex-sub"
            value={subscription}
            onChange={(e) => setSubscription(e.target.value)}
            className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
          >
            <option value="All">All Plans</option>
            {filter_options.subscription_types.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
        </div>
        <button
          type="button"
          onClick={resetFilters}
          className="inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
        >
          <Filter className="w-3.5 h-3.5" /> Reset
        </button>
      </div>

      {error && <ErrorBanner message={error} onRetry={fetchData} />}

      {/* KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-4">
        <KpiCard
          title="Total Revenue"
          value={fmtUsd(kpis.total_revenue)}
          delta={
            kpis.completed_mom_growth_pct != null
              ? `${kpis.completed_mom_growth_pct >= 0 ? '+' : ''}${kpis.completed_mom_growth_pct}% MoM (${kpis.latest_completed_month})`
              : 'Insufficient completed MoM'
          }
          deltaPositive={
            kpis.completed_mom_growth_pct != null ? kpis.completed_mom_growth_pct >= 0 : undefined
          }
          subtitle={
            [
              kpis.yoy_growth_pct != null
                ? `YoY: ${kpis.yoy_growth_pct >= 0 ? '+' : ''}${kpis.yoy_growth_pct}%`
                : null,
              kpis.partial_month
                ? `${kpis.partial_month.month} MTD (cutoff ${kpis.reporting_cutoff_date || `${kpis.partial_month.active_days}d`}): ${fmtUsd(kpis.partial_month.revenue)}`
                : kpis.reporting_cutoff_date
                  ? `Cutoff ${kpis.reporting_cutoff_date}`
                  : null,
            ]
              .filter(Boolean)
              .join(' · ') || 'Explicit reporting cutoff basis'
          }
          tooltip="MoM growth compares the latest completed calendar month as of the explicit reporting cutoff date against its adjacent prior completed month; partial trailing MTD revenue is displayed separately."
          icon={<DollarSign className="w-5 h-5" />}
        />
        <KpiCard
          title="Total Profit"
          value={fmtUsd(kpis.total_profit)}
          subtitle={kpis.profit_margin_pct != null ? `Margin: ${kpis.profit_margin_pct}%` : 'Profit unavailable'}
          icon={<Percent className="w-5 h-5" />}
        />
        <KpiCard
          title="Total Orders"
          value={kpis.total_orders.toLocaleString()}
          subtitle={`AOV: ${fmtUsd(kpis.average_order_value)}`}
          icon={<ShoppingCart className="w-5 h-5" />}
        />
        <KpiCard
          title="Total Customers"
          value={kpis.total_customers.toLocaleString()}
          subtitle={`Repeat Rate: ${kpis.repeat_customer_rate_pct}%`}
          icon={<Users className="w-5 h-5" />}
        />
        <KpiCard
          title="Avg Order Value"
          value={fmtUsd(kpis.average_order_value)}
          subtitle="Revenue / distinct orders"
          icon={<Wallet className="w-5 h-5" />}
        />
        <KpiCard
          title="30d Predicted Revenue"
          value={kpis.predicted_future_revenue_30d != null ? fmtUsd(kpis.predicted_future_revenue_30d) : 'Not trained'}
          subtitle="Champion time-series forecast"
          icon={<TrendingUp className="w-5 h-5" />}
        />
        <KpiCard
          title="Churn Risk Rate"
          value={kpis.customer_churn_rate_pct != null ? `${kpis.customer_churn_rate_pct}%` : 'Not scored'}
          subtitle={`${kpis.high_risk_customers_count} high-risk accounts`}
          deltaPositive={false}
          icon={<UserMinus className="w-5 h-5" />}
        />
        <KpiCard
          title="Retention Rate"
          value={kpis.customer_retention_rate_pct != null ? `${kpis.customer_retention_rate_pct}%` : 'Not scored'}
          subtitle="100% - Churn Rate"
          icon={<ShieldCheck className="w-5 h-5" />}
        />
        <KpiCard
          title="Repeat Customer Rate"
          value={`${kpis.repeat_customer_rate_pct}%`}
          subtitle={
            kpis.registered_customers_count != null
              ? `${kpis.repeat_buyers_count ?? kpis.total_customers}/${kpis.total_customers} active (${kpis.repeat_rate_all_registered_pct ?? 0}% of ${kpis.registered_customers_count} reg.)`
              : 'Active buyers with >1 distinct order'
          }
          tooltip="Share of transacting accounts with >1 distinct order. In the seeded 400-day B2B synthetic dataset, all 260 active buyers placed 8–29 orders (21.67% of 1,200 registered accounts)."
          icon={<Repeat className="w-5 h-5" />}
        />
        <KpiCard
          title="Champion Model"
          value={kpis.champion_model_summary ? kpis.champion_model_summary.algorithm : 'None'}
          subtitle={
            kpis.champion_model_summary
              ? `${kpis.champion_model_summary.metric_name}=${kpis.champion_model_summary.metric_value}`
              : 'Train models in MLOps'
          }
          icon={<Cpu className="w-5 h-5" />}
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard title="Monthly Revenue & Profit Trend" subtitle="Aggregated from dimensional star schema">
          {data.monthly_sales_trends.length === 0 ? (
            <EmptyState title="No sales trends" description="Load retail transactions or clear active filters." />
          ) : (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data.monthly_sales_trends}>
                  <defs>
                    <linearGradient id="blueGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#2563eb" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#2563eb" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Area isAnimationActive={false} type="monotone" dataKey="revenue" name="Revenue ($)" stroke="#2563eb" fill="url(#blueGrad)" strokeWidth={2} />
                  <Area isAnimationActive={false} type="monotone" dataKey="profit" name="Profit ($)" stroke="#0d9488" fill="transparent" strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartCard>

        <ChartCard title="Category & Regional Performance" subtitle="Revenue split across dimensions">
          {data.revenue_by_category.length === 0 ? (
            <EmptyState title="No breakdown data" description="No records matched current filters." />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.revenue_by_category} layout="vertical">
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis
                    type="number"
                    tick={{ fontSize: 10 }}
                    tickFormatter={(v) => (Number(v) >= 1_000_000 ? `$${(Number(v) / 1_000_000).toFixed(1)}M` : `$${Math.round(Number(v) / 1_000)}k`)}
                  />
                  <YAxis type="category" dataKey="category" width={110} tick={{ fontSize: 10 }} />
                  <Tooltip />
                  <Bar isAnimationActive={false} dataKey="revenue" name="Revenue ($)" fill="#2563eb" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.revenue_by_region} margin={{ bottom: 18 }}>
                  <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                  <XAxis dataKey="region" interval={0} angle={-15} textAnchor="end" height={45} tick={{ fontSize: 10 }} />
                  <YAxis
                    tick={{ fontSize: 10 }}
                    tickFormatter={(v) => (Number(v) >= 1_000_000 ? `$${(Number(v) / 1_000_000).toFixed(1)}M` : `$${Math.round(Number(v) / 1_000)}k`)}
                  />
                  <Tooltip />
                  <Bar isAnimationActive={false} dataKey="revenue" name="Revenue ($)" fill="#0d9488" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartCard>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <ChartCard title="Top Products by Revenue" subtitle="Ranked across filtered orders" className="lg:col-span-2">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                  <th className="py-2 pr-4">Product</th>
                  <th className="py-2 pr-4">Category</th>
                  <th className="py-2 pr-4 text-right">Units</th>
                  <th className="py-2 pr-4 text-right">Revenue</th>
                  <th className="py-2 text-right">Profit</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.top_products.map((p) => (
                  <tr key={p.product}>
                    <td className="py-2.5 pr-4 font-medium">{p.product}</td>
                    <td className="py-2.5 pr-4"><StatusBadge label={p.category} variant="info" /></td>
                    <td className="py-2.5 pr-4 text-right tabular-nums">{p.units_sold.toLocaleString()}</td>
                    <td className="py-2.5 pr-4 text-right font-semibold tabular-nums">{fmtUsd(p.revenue)}</td>
                    <td className="py-2.5 text-right text-teal-600 dark:text-teal-400 tabular-nums">{fmtUsd(p.profit)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </ChartCard>

        <ChartCard title="Recent Audit Activity" subtitle="Latest user, ETL & MLOps events">
          <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
            {data.recent_activities.map((a) => (
              <div key={a.id} className="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/50 border border-slate-100 dark:border-slate-800 text-xs">
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="font-semibold flex items-center gap-1.5">
                    <Activity className="w-3.5 h-3.5 text-blue-500" />
                    {a.action}
                  </span>
                  <StatusBadge label={a.category} />
                </div>
                <p className="text-slate-600 dark:text-slate-400 leading-snug">{a.description}</p>
              </div>
            ))}
          </div>
        </ChartCard>
      </div>
    </div>
  );
};
