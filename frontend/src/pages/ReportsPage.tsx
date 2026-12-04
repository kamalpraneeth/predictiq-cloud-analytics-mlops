import React, { useState } from 'react';
import { BarChart2, Download, FileSpreadsheet, FileText } from 'lucide-react';
import { apiDownload } from '../api/client';
import { ChartCard, ErrorBanner } from '../components/ui/Primitives';

const REPORTS = [
  { id: 'executive_summary', title: 'Executive Intelligence Summary', desc: 'KPIs, category breakdown, champions & drift governance.', formats: ['pdf', 'csv', 'xlsx', 'json'] },
  { id: 'sales_forecast', title: 'Sales Forecast Projections', desc: 'Daily predicted revenue with lower/upper confidence intervals.', formats: ['csv', 'xlsx', 'json'] },
  { id: 'churn_risk', title: 'Customer Churn Risk Roster', desc: 'Predicted churn probabilities, MRR at risk & retention actions.', formats: ['csv', 'xlsx', 'json'] },
  { id: 'anomalies', title: 'Anomaly Detection Audit', desc: 'Isolation Forest flagged records & statistical explanations.', formats: ['csv', 'xlsx', 'json'] },
  { id: 'data_quality', title: 'Data Quality Assessment', desc: 'Dataset versions, row counts & quality scores.', formats: ['csv', 'xlsx', 'json'] },
  { id: 'drift_monitoring', title: 'Drift Monitoring Ledger', desc: 'Evidently drift shares, PSI & retraining recommendations.', formats: ['csv', 'xlsx', 'json'] },
  { id: 'model_runs', title: 'MLflow Model Evaluation Report', desc: 'Trained algorithms, metrics & MLflow run identifiers.', formats: ['csv', 'xlsx', 'json'] },
];

export const ReportsPage: React.FC = () => {
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const exportFile = async (reportType: string, fmt: string) => {
    const k = `${reportType}-${fmt}`;
    setBusyKey(k);
    setError(null);
    try {
      await apiDownload(`/reports/export?report_type=${reportType}&export_format=${fmt}`, `predictiq_${reportType}.${fmt}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed.');
    } finally {
      setBusyKey(null);
    }
  };

  const exportPbi = async (fmt: 'zip' | 'xlsx') => {
    const k = `pbi-${fmt}`;
    setBusyKey(k);
    setError(null);
    try {
      await apiDownload(
        `/reports/powerbi-bundle?export_format=${fmt}`,
        fmt === 'zip' ? 'predictiq_powerbi_star_schema_csv.zip' : 'predictiq_powerbi_star_schema.xlsx'
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Power BI export failed.');
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}

      <ChartCard
        title="Microsoft Power BI Star Schema Integration Bundle"
        subtitle="Export dim_date, dim_customer, dim_product, dim_region, fact_sales + ML predictions for free Power BI Desktop"
      >
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-start gap-3 text-xs text-slate-600 dark:text-slate-300">
            <div className="p-2.5 rounded-lg bg-amber-50 dark:bg-amber-950/50 text-amber-600">
              <BarChart2 className="w-5 h-5" />
            </div>
            <div>
              <p className="font-semibold text-slate-900 dark:text-white">
                Zero-Cost Power BI Desktop Ready
              </p>
              <p>
                Connect via CSV/Excel bundle below or PostgreSQL views in <code className="font-mono">powerbi/sql/create_powerbi_views.sql</code>.
                DAX & Power Query M scripts live in <code className="font-mono">powerbi/</code>.
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busyKey === 'pbi-zip'} onClick={() => exportPbi('zip')} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold">
              <Download className="w-4 h-4" />
              {busyKey === 'pbi-zip' ? 'Exporting...' : 'Download Power BI CSV Bundle (.zip)'}
            </button>
            <button type="button" disabled={busyKey === 'pbi-xlsx'} onClick={() => exportPbi('xlsx')} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-amber-300 dark:border-amber-700 text-amber-700 dark:text-amber-300 text-xs font-semibold">
              <FileSpreadsheet className="w-4 h-4" />
              {busyKey === 'pbi-xlsx' ? 'Exporting...' : 'Download Star Schema Excel (.xlsx)'}
            </button>
          </div>
        </div>
      </ChartCard>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {REPORTS.map((r) => (
          <ChartCard key={r.id} title={r.title} subtitle={r.desc}>
            <div className="flex flex-wrap gap-2 pt-1">
              {r.formats.map((f) => {
                const k = `${r.id}-${f}`;
                return (
                  <button
                    key={f}
                    type="button"
                    disabled={busyKey === k}
                    onClick={() => exportFile(r.id, f)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 hover:border-blue-400 text-xs font-semibold uppercase"
                  >
                    {f === 'pdf' ? <FileText className="w-3.5 h-3.5 text-rose-500" /> : <Download className="w-3.5 h-3.5 text-blue-500" />}
                    {busyKey === k ? 'Exporting...' : f}
                  </button>
                );
              })}
            </div>
          </ChartCard>
        ))}
      </div>
    </div>
  );
};
