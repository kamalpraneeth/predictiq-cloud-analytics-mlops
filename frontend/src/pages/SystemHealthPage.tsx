import React, { useCallback, useEffect, useState } from 'react';
import { Database, HeartPulse, RefreshCw, Server } from 'lucide-react';
import { apiRequest } from '../api/client';
import { ChartCard, ErrorBanner, KpiCard, LoadingState, StatusBadge } from '../components/ui/Primitives';

interface SystemHealthData {
  status: string;
  environment?: string;
  python_version: string;
  os_platform: string;
  database_dialect: string;
  database_connected: boolean;
  storage_backend: string;
  mlflow_tracking_uri: string;
  uptime_seconds?: number;
  process_rss_mb?: number | null;
  container_memory_mb?: number | null;
  container_memory_peak_mb?: number | null;
  container_memory_limit_mb?: number | null;
  disk_free_mb?: number;
  disk_used_pct?: number;
  http_requests_total?: number;
  http_errors_total?: number;
  scheduler: { running: boolean; jobs: Array<{ id: string; next_run_time: string | null }> };
  counts: Record<string, number>;
  timestamp: string;
}

export const SystemHealthPage: React.FC = () => {
  const [health, setHealth] = useState<SystemHealthData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadHealth = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setHealth(await apiRequest<SystemHealthData>('/system/health'));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed loading system health.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadHealth();
  }, [loadHealth]);

  if (loading) return <LoadingState label="Checking service telemetry..." />;
  if (error) return <ErrorBanner message={error} onRetry={loadHealth} />;
  if (!health) return null;

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard title="API Status" value={health.status.toUpperCase()} subtitle={`Python ${health.python_version}`} icon={<HeartPulse className="w-5 h-5" />} />
        <KpiCard title="Database" value={health.database_dialect.toUpperCase()} subtitle={health.database_connected ? 'Connected' : 'Error'} icon={<Database className="w-5 h-5" />} />
        <KpiCard title="Storage Backend" value={health.storage_backend.toUpperCase()} subtitle="Local / S3 abstraction" icon={<Server className="w-5 h-5" />} />
        <KpiCard title="Scheduler (APScheduler)" value={health.scheduler.running ? 'RUNNING' : 'IDLE'} subtitle={`${health.scheduler.jobs.length} active job(s)`} icon={<RefreshCw className="w-5 h-5" />} />
      </div>

      <ChartCard
        title="Platform Entity Telemetry & Endpoints"
        subtitle={`Last checked: ${health.timestamp}`}
        action={
          <button type="button" onClick={loadHealth} className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium">
            <RefreshCw className="w-3.5 h-3.5" /> Refresh
          </button>
        }
      >
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-4 text-xs">
          {Object.entries(health.counts).map(([k, v]) => (
            <div key={k} className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60">
              <p className="text-slate-500 capitalize">{k.replace('_', ' ')}</p>
              <p className="text-xl font-bold mt-1">{v}</p>
            </div>
          ))}
        </div>
        <div className="mt-4 pt-4 border-t border-slate-200 dark:border-slate-800 flex flex-wrap gap-3 text-xs">
          {health.process_rss_mb != null && <StatusBadge label={`RSS RAM: ${health.process_rss_mb} MB`} variant="teal" />}
          {health.container_memory_mb != null && (
            <StatusBadge
              label={`Container RAM: ${health.container_memory_mb} MB${health.container_memory_limit_mb ? ` / ${health.container_memory_limit_mb} MB` : ''}`}
              variant="info"
            />
          )}
          {health.container_memory_peak_mb != null && (
            <StatusBadge label={`Container Peak RAM: ${health.container_memory_peak_mb} MB`} />
          )}
          {health.uptime_seconds != null && <StatusBadge label={`Uptime: ${health.uptime_seconds}s`} variant="info" />}
          {health.disk_free_mb != null && (
            <StatusBadge label={`Disk Free: ${health.disk_free_mb} MB (${health.disk_used_pct ?? 0}% used)`} />
          )}
          {health.http_requests_total != null && (
            <StatusBadge
              label={`Requests: ${health.http_requests_total} · Errors: ${health.http_errors_total ?? 0}`}
              variant={(health.http_errors_total ?? 0) === 0 ? 'success' : 'warning'}
            />
          )}
          <StatusBadge label={`OS: ${health.os_platform}`} />
          <StatusBadge label={`MLflow: ${health.mlflow_tracking_uri}`} variant="teal" />
          <StatusBadge label="Prometheus: /api/v1/metrics" variant="info" />
          <StatusBadge label="Swagger OpenAPI: /docs" variant="info" />
        </div>
      </ChartCard>
    </div>
  );
};
