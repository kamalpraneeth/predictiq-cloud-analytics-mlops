import React, { useCallback, useEffect, useState } from 'react';
import {
  Database,
  Download,
  Eye,
  FlaskConical,
  Globe,
  Play,
  Trash2,
  Upload,
} from 'lucide-react';
import { apiDownload, apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import {
  ChartCard,
  EmptyState,
  ErrorBanner,
  LoadingState,
  StatusBadge,
  SuccessBanner,
} from '../components/ui/Primitives';
import type { DatasetItem, DatasetPreviewOut } from '../types';

export const DatasetsPage: React.FC = () => {
  const { user } = useAuth();
  const canEdit = user?.role === 'admin' || user?.role === 'analyst';
  const isAdmin = user?.role === 'admin';

  const [datasets, setDatasets] = useState<DatasetItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [datasetName, setDatasetName] = useState('');
  const [datasetType, setDatasetType] = useState('retail_transactions');
  const [restUrl, setRestUrl] = useState('');
  const [restName, setRestName] = useState('');
  const [synSeed, setSynSeed] = useState(42);

  const [preview, setPreview] = useState<DatasetPreviewOut | null>(null);

  const loadDatasets = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setDatasets(await apiRequest<DatasetItem[]>('/datasets'));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed loading datasets.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDatasets();
  }, [loadDatasets]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!uploadFile) return;
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      const fd = new FormData();
      fd.append('file', uploadFile);
      if (datasetName.trim()) fd.append('name', datasetName.trim());
      fd.append('dataset_type', datasetType);
      const created = await apiRequest<DatasetItem>('/datasets/upload', { method: 'POST', body: fd });
      setSuccess(`Uploaded '${created.name}' (${created.version}, ${created.row_count} rows, quality=${created.quality_score}%).`);
      setUploadFile(null);
      setDatasetName('');
      await loadDatasets();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleRestIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!restUrl.trim() || !restName.trim()) return;
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      const created = await apiRequest<DatasetItem>('/datasets/ingest-rest', {
        method: 'POST',
        body: JSON.stringify({ url: restUrl.trim(), name: restName.trim(), dataset_type: datasetType, run_etl: true }),
      });
      setSuccess(`Ingested REST feed '${created.name}' (${created.row_count} rows).`);
      setRestUrl('');
      setRestName('');
      await loadDatasets();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'REST ingestion failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleSynthetic = async (type: 'retail_transactions' | 'customer_churn' | 'anomaly_transactions') => {
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      const created = await apiRequest<DatasetItem>('/datasets/synthetic', {
        method: 'POST',
        body: JSON.stringify({ dataset_type: type, seed: synSeed, run_etl: true }),
      });
      setSuccess(`Generated ${created.name} (${created.version}) and executed ETL (quality=${created.quality_score}%).`);
      await loadDatasets();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Synthetic generation failed.');
    } finally {
      setBusy(false);
    }
  };

  const handlePublicImport = async (sourceId: 'ibm_telco_churn' | 'uci_online_retail') => {
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      const created = await apiRequest<DatasetItem>(`/datasets/public?source_id=${sourceId}&run_etl=true`, {
        method: 'POST',
      });
      setSuccess(`Imported public dataset ${created.name} (${created.row_count} rows).`);
      await loadDatasets();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Public dataset download failed (offline or blocked); use synthetic fallback.');
    } finally {
      setBusy(false);
    }
  };

  const handlePreview = async (id: number) => {
    setError(null);
    try {
      setPreview(await apiRequest<DatasetPreviewOut>(`/datasets/${id}/preview?limit=30`));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Preview failed.');
    }
  };

  const handleRunEtl = async (id: number) => {
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await apiRequest('/etl/run', { method: 'POST', body: JSON.stringify({ dataset_id: id, load_mode: 'incremental' }) });
      setSuccess(`Incremental ETL pipeline completed for dataset #${id}.`);
      await loadDatasets();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'ETL execution failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (id: number) => {
    setBusy(true);
    setError(null);
    try {
      await apiRequest(`/datasets/${id}`, { method: 'DELETE' });
      if (preview?.dataset_id === id) setPreview(null);
      setSuccess(`Deleted dataset #${id}.`);
      await loadDatasets();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Delete failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      {error && <ErrorBanner message={error} onRetry={loadDatasets} />}
      {success && <SuccessBanner message={success} />}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <ChartCard
          title="Upload File (CSV / Excel / JSON)"
          subtitle="Automatic versioning, SHA-256 hashing & Pandera schema checks (max 25 MB)"
          className="lg:col-span-2"
        >
          <form onSubmit={handleUpload} className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
            <div>
              <label htmlFor="ds-name" className="block text-xs font-medium mb-1">Dataset Name</label>
              <input
                id="ds-name"
                type="text"
                value={datasetName}
                onChange={(e) => setDatasetName(e.target.value)}
                placeholder="Enterprise Retail Orders"
                disabled={!canEdit}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
              />
            </div>
            <div>
              <label htmlFor="ds-type" className="block text-xs font-medium mb-1">Target Domain</label>
              <select
                id="ds-type"
                value={datasetType}
                onChange={(e) => setDatasetType(e.target.value)}
                disabled={!canEdit}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
              >
                <option value="retail_transactions">Retail Sales</option>
                <option value="customer_churn">Customer Churn</option>
                <option value="anomaly_transactions">Anomaly Telemetry</option>
                <option value="custom">Custom Tabular</option>
              </select>
            </div>
            <div>
              <label htmlFor="ds-file" className="block text-xs font-medium mb-1">CSV / XLSX / JSON</label>
              <input
                id="ds-file"
                type="file"
                accept=".csv,.xlsx,.xls,.json"
                disabled={!canEdit}
                onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
                className="w-full text-xs file:mr-2 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:bg-blue-50 file:text-blue-700 dark:file:bg-blue-950 dark:file:text-blue-300"
              />
            </div>
            <div className="sm:col-span-3 flex justify-end">
              <button
                type="submit"
                disabled={!canEdit || !uploadFile || busy}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold"
              >
                <Upload className="w-4 h-4" /> Upload & Profile
              </button>
            </div>
          </form>

          <form onSubmit={handleRestIngest} className="mt-5 pt-4 border-t border-slate-200 dark:border-slate-800 grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
            <div>
              <label htmlFor="rest-name" className="block text-xs font-medium mb-1">REST Feed Name</label>
              <input
                id="rest-name"
                type="text"
                value={restName}
                onChange={(e) => setRestName(e.target.value)}
                placeholder="External Order API"
                disabled={!canEdit}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
              />
            </div>
            <div>
              <label htmlFor="rest-url" className="block text-xs font-medium mb-1">REST JSON/CSV Endpoint</label>
              <input
                id="rest-url"
                type="url"
                value={restUrl}
                onChange={(e) => setRestUrl(e.target.value)}
                placeholder="https://example.com/data.json"
                disabled={!canEdit}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
              />
            </div>
            <button
              type="submit"
              disabled={!canEdit || !restUrl || !restName || busy}
              className="inline-flex items-center justify-center gap-2 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-50 text-xs font-semibold"
            >
              <Globe className="w-4 h-4 text-teal-500" /> Ingest REST Feed
            </button>
          </form>
        </ChartCard>

        <ChartCard title="Demo & Public Datasets" subtitle="Fixed-seed synthetic fallback or UCI / IBM public datasets">
          <div className="space-y-2.5">
            <div>
              <label htmlFor="syn-seed" className="block text-[11px] text-slate-500 mb-1">Random Seed</label>
              <input
                id="syn-seed"
                type="number"
                value={synSeed}
                onChange={(e) => setSynSeed(Number(e.target.value))}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
              />
            </div>
            <button
              type="button"
              disabled={!canEdit || busy}
              onClick={() => handleSynthetic('retail_transactions')}
              className="w-full flex items-center justify-between px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:border-blue-400 text-xs font-medium disabled:opacity-50"
            >
              <span className="flex items-center gap-2"><FlaskConical className="w-4 h-4 text-amber-500" /> Retail Sales Demo</span>
              <span className="text-[11px] text-blue-500">+ ETL</span>
            </button>
            <button
              type="button"
              disabled={!canEdit || busy}
              onClick={() => handleSynthetic('customer_churn')}
              className="w-full flex items-center justify-between px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:border-blue-400 text-xs font-medium disabled:opacity-50"
            >
              <span className="flex items-center gap-2"><FlaskConical className="w-4 h-4 text-amber-500" /> Customer Churn Demo</span>
              <span className="text-[11px] text-blue-500">+ ETL</span>
            </button>
            <button
              type="button"
              disabled={!canEdit || busy}
              onClick={() => handleSynthetic('anomaly_transactions')}
              className="w-full flex items-center justify-between px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:border-blue-400 text-xs font-medium disabled:opacity-50"
            >
              <span className="flex items-center gap-2"><FlaskConical className="w-4 h-4 text-amber-500" /> Anomaly Telemetry Demo</span>
              <span className="text-[11px] text-blue-500">+ ETL</span>
            </button>
            <button
              type="button"
              disabled={!canEdit || busy}
              onClick={() => handlePublicImport('ibm_telco_churn')}
              className="w-full flex items-center justify-between px-3 py-2 rounded-lg border border-teal-200 dark:border-teal-800 bg-teal-50/40 dark:bg-teal-950/30 text-xs font-medium disabled:opacity-50"
            >
              <span className="flex items-center gap-2"><Globe className="w-4 h-4 text-teal-600" /> Import Public IBM Telco Churn</span>
            </button>
            <button
              type="button"
              disabled={!canEdit || busy}
              onClick={() => handlePublicImport('uci_online_retail')}
              className="w-full flex items-center justify-between px-3 py-2 rounded-lg border border-teal-200 dark:border-teal-800 bg-teal-50/40 dark:bg-teal-950/30 text-xs font-medium disabled:opacity-50"
            >
              <span className="flex items-center gap-2"><Globe className="w-4 h-4 text-teal-600" /> Import Public UCI Online Retail</span>
            </button>
          </div>
        </ChartCard>
      </div>

      <ChartCard title="Dataset Catalog & Lineage" subtitle={`${datasets.length} versioned dataset(s)`}>
        {loading ? (
          <LoadingState />
        ) : datasets.length === 0 ? (
          <EmptyState title="No datasets ingested" description="Upload a file or seed a demonstration dataset above." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                  <th className="py-2 pr-3">Name</th>
                  <th className="py-2 pr-3">Version</th>
                  <th className="py-2 pr-3">Domain</th>
                  <th className="py-2 pr-3">Origin</th>
                  <th className="py-2 pr-3 text-right">Rows × Cols</th>
                  <th className="py-2 pr-3 text-right">Quality</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {datasets.map((ds) => (
                  <tr key={ds.id}>
                    <td className="py-2.5 pr-3 font-medium">
                      <span className="inline-flex items-center gap-2">
                        <Database className="w-4 h-4 text-blue-500 shrink-0" />
                        {ds.name}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3 font-mono">{ds.version}</td>
                    <td className="py-2.5 pr-3">{ds.dataset_type}</td>
                    <td className="py-2.5 pr-3">
                      <StatusBadge
                        label={ds.is_synthetic ? 'Synthetic Demo' : ds.source_type}
                        variant={ds.is_synthetic ? 'warning' : 'teal'}
                      />
                    </td>
                    <td className="py-2.5 pr-3 text-right tabular-nums">
                      {ds.row_count.toLocaleString()} × {ds.column_count}
                    </td>
                    <td className="py-2.5 pr-3 text-right font-semibold">{ds.quality_score ?? '—'}%</td>
                    <td className="py-2.5 pr-3">
                      <StatusBadge label={ds.status} variant={ds.status === 'cleaned' ? 'success' : 'default'} />
                    </td>
                    <td className="py-2.5 text-right">
                      <div className="inline-flex items-center gap-1">
                        <button type="button" onClick={() => handlePreview(ds.id)} title="Preview" className="p-1.5 rounded border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800">
                          <Eye className="w-3.5 h-3.5" />
                        </button>
                        {canEdit && (
                          <button type="button" disabled={busy} onClick={() => handleRunEtl(ds.id)} title="Run ETL" className="p-1.5 rounded border border-blue-200 dark:border-blue-800 text-blue-600 hover:bg-blue-50 dark:hover:bg-blue-950">
                            <Play className="w-3.5 h-3.5" />
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => apiDownload(`/datasets/${ds.id}/download?export_format=csv`, `${ds.original_filename.replace(/\.[^.]+$/, '')}_cleaned.csv`)}
                          title="Download Cleaned CSV"
                          className="p-1.5 rounded border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
                        >
                          <Download className="w-3.5 h-3.5" />
                        </button>
                        {isAdmin && (
                          <button type="button" disabled={busy} onClick={() => handleDelete(ds.id)} title="Delete" className="p-1.5 rounded border border-rose-200 dark:border-rose-900 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950">
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </ChartCard>

      {preview && (
        <ChartCard
          title={`Preview: ${preview.name} (${preview.version_tag})`}
          subtitle={`Showing ${preview.rows.length} of ${preview.total_rows.toLocaleString()} rows (${preview.version})`}
          action={
            <button type="button" onClick={() => setPreview(null)} className="text-xs text-slate-500 hover:text-slate-900 dark:hover:text-white">
              Close
            </button>
          }
        >
          <div className="overflow-x-auto max-h-80">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 bg-slate-50 dark:bg-slate-800">
                <tr>
                  {preview.columns.map((c) => (
                    <th key={c} className="py-2 px-3 font-semibold whitespace-nowrap">{c}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {preview.rows.map((r, i) => (
                  <tr key={i}>
                    {preview.columns.map((c) => (
                      <td key={c} className="py-1.5 px-3 whitespace-nowrap">
                        {r[c] == null ? <span className="text-rose-400 italic">null</span> : String(r[c])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </ChartCard>
      )}
    </div>
  );
};
