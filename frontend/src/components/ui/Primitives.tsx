import React from 'react';
import {
  AlertCircle,
  CheckCircle2,
  FlaskConical,
  HelpCircle,
  Inbox,
  Loader2,
  RefreshCw,
} from 'lucide-react';

export const StatusBadge: React.FC<{
  label: string;
  variant?: 'default' | 'success' | 'warning' | 'danger' | 'info' | 'teal';
}> = ({ label, variant = 'default' }) => {
  const styles: Record<string, string> = {
    default:
      'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
    success:
      'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800',
    warning:
      'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800',
    danger:
      'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800',
    info: 'bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-950/60 dark:text-blue-300 dark:border-blue-800',
    teal: 'bg-teal-50 text-teal-700 border-teal-200 dark:bg-teal-950/60 dark:text-teal-300 dark:border-teal-800',
  };
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${styles[variant]}`}
    >
      {label}
    </span>
  );
};

export const TooltipHint: React.FC<{ text: string }> = ({ text }) => (
  <span className="relative group inline-flex items-center ml-1 align-middle">
    <HelpCircle
      className="w-3.5 h-3.5 text-slate-400 hover:text-blue-500 cursor-help"
      aria-label={text}
    />
    <span
      role="tooltip"
      className="pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity duration-150 absolute bottom-full left-1/2 -translate-x-1/2 mb-1.5 z-40 w-56 rounded-lg bg-slate-900 dark:bg-slate-800 text-white text-xs px-2.5 py-1.5 shadow-lg border border-slate-700"
    >
      {text}
    </span>
  </span>
);

export const KpiCard: React.FC<{
  title: string;
  value: string;
  subtitle?: string;
  delta?: string;
  deltaPositive?: boolean;
  icon: React.ReactNode;
  tooltip?: string;
}> = ({ title, value, subtitle, delta, deltaPositive, icon, tooltip }) => (
  <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm hover:shadow-md transition-shadow">
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400 flex items-center">
          {title}
          {tooltip && <TooltipHint text={tooltip} />}
        </p>
        <p
          title={value}
          className="mt-2 text-base xl:text-lg font-bold text-slate-900 dark:text-white tracking-tight truncate"
        >
          {value}
        </p>
      </div>
      <div className="p-2.5 rounded-lg bg-blue-50 dark:bg-blue-950/60 text-blue-600 dark:text-blue-400 shrink-0">
        {icon}
      </div>
    </div>
    {(delta || subtitle) && (
      <div className="mt-3 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs">
        {delta && (
          <span
            className={`font-semibold ${
              deltaPositive === undefined
                ? 'text-slate-600 dark:text-slate-300'
                : deltaPositive
                  ? 'text-teal-600 dark:text-teal-400'
                  : 'text-rose-600 dark:text-rose-400'
            }`}
          >
            {delta}
          </span>
        )}
        {subtitle && (
          <span className="text-slate-500 dark:text-slate-400 leading-snug">
            {subtitle}
          </span>
        )}
      </div>
    )}
  </div>
);

export const ChartCard: React.FC<{
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}> = ({ title, subtitle, action, children, className = '' }) => (
  <section
    className={`bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm ${className}`}
  >
    <div className="flex flex-wrap items-start justify-between gap-2 mb-4">
      <div>
        <h3 className="text-base font-semibold text-slate-900 dark:text-white">
          {title}
        </h3>
        {subtitle && (
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            {subtitle}
          </p>
        )}
      </div>
      {action && <div>{action}</div>}
    </div>
    {children}
  </section>
);

export const LoadingState: React.FC<{ label?: string }> = ({
  label = 'Loading enterprise telemetry...',
}) => (
  <div
    role="status"
    className="flex flex-col items-center justify-center py-14 text-slate-500 dark:text-slate-400"
  >
    <Loader2 className="w-8 h-8 animate-spin text-blue-600 dark:text-blue-400 mb-3" />
    <p className="text-sm font-medium">{label}</p>
  </div>
);

export const ErrorBanner: React.FC<{
  message: string;
  onRetry?: () => void;
}> = ({ message, onRetry }) => (
  <div
    role="alert"
    className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-xl border border-rose-200 dark:border-rose-900/70 bg-rose-50 dark:bg-rose-950/40 text-rose-800 dark:text-rose-200"
  >
    <div className="flex items-center gap-2.5 text-sm">
      <AlertCircle className="w-5 h-5 shrink-0 text-rose-600 dark:text-rose-400" />
      <span>{message}</span>
    </div>
    {onRetry && (
      <button
        type="button"
        onClick={onRetry}
        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-rose-600 text-white hover:bg-rose-700 transition-colors"
      >
        <RefreshCw className="w-3.5 h-3.5" />
        Retry
      </button>
    )}
  </div>
);

export const SuccessBanner: React.FC<{ message: string }> = ({ message }) => (
  <div
    role="status"
    className="flex items-center gap-2.5 p-3.5 rounded-xl border border-teal-200 dark:border-teal-900/60 bg-teal-50 dark:bg-teal-950/40 text-teal-800 dark:text-teal-200 text-xs font-medium"
  >
    <CheckCircle2 className="w-4 h-4 shrink-0 text-teal-600 dark:text-teal-400" />
    <span>{message}</span>
  </div>
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <div className="flex flex-col items-center justify-center text-center py-12 px-4 border border-dashed border-slate-300 dark:border-slate-700 rounded-xl bg-slate-50/50 dark:bg-slate-900/40">
    <Inbox className="w-10 h-10 text-slate-400 dark:text-slate-500 mb-3" />
    <h4 className="text-sm font-semibold text-slate-800 dark:text-slate-200">
      {title}
    </h4>
    <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 max-w-md">
      {description}
    </p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);

export const SyntheticNoticeBanner: React.FC<{ visible: boolean }> = ({
  visible,
}) => {
  if (!visible) return null;
  return (
    <div className="flex items-center gap-2.5 px-4 py-2.5 rounded-xl border border-amber-200 dark:border-amber-900/60 bg-amber-50/80 dark:bg-amber-950/30 text-amber-800 dark:text-amber-200 text-xs">
      <FlaskConical className="w-4 h-4 shrink-0 text-amber-600 dark:text-amber-400" />
      <span>
        <strong>Synthetic Demonstration Data Active:</strong> Values shown include
        reproducible demonstration records labeled{' '}
        <code className="font-mono">[SYNTHETIC DEMO]</code>. Upload your own
        CSV/Excel/JSON data on the Data Management page anytime.
      </span>
    </div>
  );
};
