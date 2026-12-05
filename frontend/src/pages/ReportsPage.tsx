import React, { useEffect, useState } from 'react';
import { BarChart2, Download, FileSpreadsheet, FileText, Maximize2, X } from 'lucide-react';
import { apiDownload, apiFetchBlobUrl } from '../api/client';
import { ChartCard, ErrorBanner, StatusBadge } from '../components/ui/Primitives';

const POWERBI_PAGES = [
  {
    id: '01_executive_overview.png',
    title: 'Executive Overview',
    caption: 'KPI cards ($8.41M rev, $4.37M profit, 52.00% margin, +4.81% completed MoM), monthly trend, region & product benchmarks, Reset bookmark.',
  },
  {
    id: '02_sales_analytics.png',
    title: 'Sales Analytics',
    caption: 'Completed full-month ($702.65K) vs partial MTD ($80.30K) split, Category -> Product drill-down, YoY & payment method mix.',
  },
  {
    id: '03_customer_analytics.png',
    title: 'Customer Analytics',
    caption: 'Churn (43.73%), Active (100.00%) vs All-Registered (21.67%) repeat rates, RFM behavior & right-click Customer 360 Drill-Through.',
  },
  {
    id: '04_regional_product.png',
    title: 'Regional & Product',
    caption: 'Territory comparison (North America lead), product hierarchy treemap, margin rankings & transparent geocoding scope note.',
  },
  {
    id: '05_predictive_intelligence.png',
    title: 'Predictive Intelligence',
    caption: '30d revenue forecast ($640.37K) with Approx. 95% residual CI, contract churn drivers, statistical anomaly telemetry & MLflow versions.',
  },
];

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
  const [activeShotIdx, setActiveShotIdx] = useState(0);
  const [shotUrls, setShotUrls] = useState<Record<string, string>>({});
  const [zoomedShot, setZoomedShot] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const created: string[] = [];
    Promise.all(
      POWERBI_PAGES.map(async (p) => {
        try {
          const url = await apiFetchBlobUrl(`/reports/powerbi-screenshot/${p.id}`);
          created.push(url);
          return [p.id, url] as const;
        } catch {
          return null;
        }
      })
    ).then((pairs) => {
      if (!active) return;
      const map: Record<string, string> = {};
      for (const pair of pairs) {
        if (pair) map[pair[0]] = pair[1];
      }
      setShotUrls(map);
    });
    return () => {
      active = false;
      created.forEach((u) => window.URL.revokeObjectURL(u));
    };
  }, []);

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

  const exportPbi = async (fmt: 'zip' | 'xlsx' | 'pbix') => {
    const k = `pbi-${fmt}`;
    setBusyKey(k);
    setError(null);
    try {
      if (fmt === 'pbix') {
        await apiDownload('/reports/powerbi-pbix', 'PredictIQ_Enterprise_Analytics.pbix');
      } else {
        await apiDownload(
          `/reports/powerbi-bundle?export_format=${fmt}`,
          fmt === 'zip' ? 'predictiq_powerbi_star_schema_csv.zip' : 'predictiq_powerbi_star_schema.xlsx'
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Power BI export failed.');
    } finally {
      setBusyKey(null);
    }
  };

  const activeShot = POWERBI_PAGES[activeShotIdx];
  const activeShotUrl = shotUrls[activeShot.id];

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} />}

      <ChartCard
        title="Microsoft Power BI Desktop Showcase & Star Schema Bundle"
        subtitle="11-table TMDL Semantic Model · 8 Star-Schema Relationships · 63 DAX Measures · Report Tooltip · Customer Drill-Through"
        action={<StatusBadge label="Genuine Power BI Desktop 2.160 Captures" variant="teal" />}
      >
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-start gap-3 text-xs text-slate-600 dark:text-slate-300 max-w-2xl">
              <div className="p-2.5 rounded-lg bg-amber-50 dark:bg-amber-950/50 text-amber-600 shrink-0">
                <BarChart2 className="w-5 h-5" />
              </div>
              <div>
                <p className="font-semibold text-slate-900 dark:text-white">
                  Zero-Cost Microsoft Power BI Desktop Free Deliverables
                </p>
                <p>
                  These gallery images are genuine screenshots exported directly from{' '}
                  <strong>Microsoft Power BI Desktop Free</strong> (not paid Pro/Premium Power BI Embedded iframes).
                  Download the native compiled <code className="font-mono">.pbix</code> file or star-schema CSV/Excel bundle below to interact locally with slicers, drill-down, and drill-through.
                </p>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busyKey === 'pbi-pbix'}
                onClick={() => exportPbi('pbix')}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold shadow-sm"
              >
                <Download className="w-4 h-4" />
                {busyKey === 'pbi-pbix' ? 'Downloading...' : 'Download Native Report (.pbix)'}
              </button>
              <button
                type="button"
                disabled={busyKey === 'pbi-zip'}
                onClick={() => exportPbi('zip')}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold"
              >
                <Download className="w-4 h-4" />
                {busyKey === 'pbi-zip' ? 'Exporting...' : 'Download CSV Bundle (.zip)'}
              </button>
              <button
                type="button"
                disabled={busyKey === 'pbi-xlsx'}
                onClick={() => exportPbi('xlsx')}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-amber-300 dark:border-amber-700 text-amber-700 dark:text-amber-300 text-xs font-semibold"
              >
                <FileSpreadsheet className="w-4 h-4" />
                {busyKey === 'pbi-xlsx' ? 'Exporting...' : 'Download Excel (.xlsx)'}
              </button>
            </div>
          </div>

          <div className="border border-slate-200 dark:border-slate-800 rounded-xl p-3 bg-slate-50/70 dark:bg-slate-950/60">
            <div className="flex flex-wrap gap-1.5 mb-3">
              {POWERBI_PAGES.map((p, idx) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => setActiveShotIdx(idx)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                    idx === activeShotIdx
                      ? 'bg-blue-600 text-white shadow-sm'
                      : 'bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300 hover:border-blue-400'
                  }`}
                >
                  {idx + 1}. {p.title}
                </button>
              ))}
            </div>

            {activeShotUrl ? (
              <div className="space-y-2">
                <div className="relative group rounded-lg overflow-hidden border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
                  <img
                    src={activeShotUrl}
                    alt={`Power BI Desktop Capture - ${activeShot.title}`}
                    className="w-full max-h-[480px] object-contain mx-auto"
                  />
                  <button
                    type="button"
                    onClick={() => setZoomedShot(activeShotUrl)}
                    className="absolute bottom-3 right-3 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900/80 hover:bg-slate-900 text-white text-xs font-medium shadow"
                  >
                    <Maximize2 className="w-3.5 h-3.5" /> Zoom Capture
                  </button>
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-400 px-1">
                  <strong>{activeShot.title}:</strong> {activeShot.caption}
                </p>
              </div>
            ) : (
              <p className="text-xs text-slate-500 py-8 text-center">
                Loading genuine Power BI Desktop capture preview...
              </p>
            )}
          </div>
        </div>
      </ChartCard>

      {zoomedShot && (
        <div
          className="fixed inset-0 z-50 bg-slate-950/85 flex items-center justify-center p-4"
          onClick={() => setZoomedShot(null)}
        >
          <div className="relative max-w-6xl w-full" onClick={(e) => e.stopPropagation()}>
            <button
              type="button"
              onClick={() => setZoomedShot(null)}
              aria-label="Close zoomed preview"
              className="absolute -top-10 right-0 p-2 rounded-lg bg-slate-800 text-white hover:bg-slate-700"
            >
              <X className="w-4 h-4" />
            </button>
            <img src={zoomedShot} alt="Zoomed Power BI Desktop capture" className="w-full rounded-xl shadow-2xl" />
          </div>
        </div>
      )}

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
