import React, { useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Bot,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Database,
  FileDown,
  GitBranch,
  HeartPulse,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Settings,
  ShieldAlert,
  Sparkles,
  Sun,
  TrendingUp,
  UserCheck,
  UserMinus,
  Users,
  Workflow,
  X,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useTheme } from '../../context/ThemeContext';
import { StatusBadge } from '../ui/Primitives';

interface NavSection {
  title: string;
  items: Array<{ label: string; path: string; icon: React.ReactNode }>;
}

const NAV_SECTIONS: NavSection[] = [
  {
    title: 'Intelligence',
    items: [
      { label: 'Executive Overview', path: '/', icon: <LayoutDashboard className="w-4 h-4" /> },
      { label: 'Sales Analytics', path: '/analytics/sales', icon: <BarChart3 className="w-4 h-4" /> },
      { label: 'Customer Analytics', path: '/analytics/customers', icon: <UserCheck className="w-4 h-4" /> },
      { label: 'AI Assistant', path: '/assistant', icon: <Bot className="w-4 h-4" /> },
    ],
  },
  {
    title: 'Data Engineering',
    items: [
      { label: 'Data Management', path: '/datasets', icon: <Database className="w-4 h-4" /> },
      { label: 'ETL Pipeline', path: '/etl', icon: <Workflow className="w-4 h-4" /> },
    ],
  },
  {
    title: 'Predictive ML & XAI',
    items: [
      { label: 'Churn Prediction', path: '/churn', icon: <UserMinus className="w-4 h-4" /> },
      { label: 'Sales Forecasting', path: '/forecasting', icon: <TrendingUp className="w-4 h-4" /> },
      { label: 'Segmentation', path: '/segmentation', icon: <Users className="w-4 h-4" /> },
      { label: 'Anomaly Detection', path: '/anomalies', icon: <ShieldAlert className="w-4 h-4" /> },
    ],
  },
  {
    title: 'MLOps & Monitoring',
    items: [
      { label: 'Training & MLflow', path: '/training', icon: <Cpu className="w-4 h-4" /> },
      { label: 'Model Registry', path: '/registry', icon: <GitBranch className="w-4 h-4" /> },
      { label: 'Model Monitoring', path: '/monitoring', icon: <Activity className="w-4 h-4" /> },
    ],
  },
  {
    title: 'BI, Health & Admin',
    items: [
      { label: 'Reports & Power BI', path: '/reports', icon: <FileDown className="w-4 h-4" /> },
      { label: 'System Health', path: '/system-health', icon: <HeartPulse className="w-4 h-4" /> },
      { label: 'Settings', path: '/settings', icon: <Settings className="w-4 h-4" /> },
    ],
  },
];

export const AppShell: React.FC = () => {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();

  const currentTitle =
    NAV_SECTIONS.flatMap((s) => s.items).find((i) => i.path === location.pathname)?.label ||
    'PredictIQ Platform';

  const sidebarContent = (
    <div className="flex flex-col h-full bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800">
      <div className="flex items-center justify-between h-16 px-4 border-b border-slate-200 dark:border-slate-800">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-blue-600 to-teal-500 flex items-center justify-center text-white shrink-0 shadow-sm">
            <Sparkles className="w-4 h-4" />
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <span className="font-bold text-slate-900 dark:text-white tracking-tight block leading-none">
                PredictIQ
              </span>
              <span className="text-[10px] uppercase tracking-widest text-teal-600 dark:text-teal-400 font-semibold">
                Enterprise BI & MLOps
              </span>
            </div>
          )}
        </div>
        <button
          type="button"
          onClick={() => setCollapsed((c) => !c)}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="hidden lg:inline-flex p-1.5 rounded-lg text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
        >
          {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
        </button>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          aria-label="Close navigation"
          className="lg:hidden p-1.5 rounded-lg text-slate-400 hover:text-slate-700"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <nav aria-label="Primary Navigation" className="flex-1 overflow-y-auto py-3 px-2.5 space-y-4">
        {NAV_SECTIONS.map((section) => (
          <div key={section.title}>
            {!collapsed && (
              <p className="px-2.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                {section.title}
              </p>
            )}
            <div className="space-y-0.5">
              {section.items.map((item) => (
                <NavLink
                  key={item.path}
                  to={item.path}
                  end={item.path === '/'}
                  onClick={() => setMobileOpen(false)}
                  title={collapsed ? item.label : undefined}
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-2.5 py-2 rounded-lg text-xs font-medium transition-colors ${
                      isActive
                        ? 'bg-blue-50 text-blue-700 dark:bg-blue-950/70 dark:text-blue-300'
                        : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800/70 dark:hover:text-slate-100'
                    } ${collapsed ? 'justify-center' : ''}`
                  }
                >
                  <span className="shrink-0">{item.icon}</span>
                  {!collapsed && <span className="truncate">{item.label}</span>}
                </NavLink>
              ))}
            </div>
          </div>
        ))}
      </nav>

      <div className="p-3 border-t border-slate-200 dark:border-slate-800">
        {!collapsed && user && (
          <div className="mb-2 px-2 py-1.5 rounded-lg bg-slate-50 dark:bg-slate-800/60">
            <p className="text-xs font-semibold text-slate-800 dark:text-slate-200 truncate">
              {user.full_name}
            </p>
            <div className="flex items-center justify-between mt-1">
              <span className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                {user.email}
              </span>
              <StatusBadge label={user.role} variant="teal" />
            </div>
          </div>
        )}
        <button
          type="button"
          onClick={() => logout()}
          className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-xs font-medium text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-950/40 transition-colors ${
            collapsed ? 'justify-center' : ''
          }`}
        >
          <LogOut className="w-4 h-4 shrink-0" />
          {!collapsed && <span>Sign Out</span>}
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-slate-950">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:px-3 focus:py-2 focus:rounded-lg focus:bg-blue-600 focus:text-white focus:text-xs focus:font-semibold"
      >
        Skip to main content
      </a>
      <aside
        className={`hidden lg:block shrink-0 transition-all duration-200 ${
          collapsed ? 'w-[72px]' : 'w-64'
        }`}
      >
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-slate-950/60" onClick={() => setMobileOpen(false)} />
          <div className="relative w-64 max-w-[80vw] h-full z-10">{sidebarContent}</div>
        </div>
      )}

      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 h-16 bg-white/85 dark:bg-slate-900/85 backdrop-blur border-b border-slate-200 dark:border-slate-800 px-4 sm:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="lg:hidden p-2 rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <Menu className="w-5 h-5" />
            </button>
            <h1 className="text-lg font-semibold text-slate-900 dark:text-white truncate">
              {currentTitle}
            </h1>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            {(user?.is_demo || user?.role === 'viewer') && (
              <>
                <span className="hidden sm:inline">
                  <StatusBadge
                    label={user?.is_demo ? 'Interactive Product Demo · Read-Only' : 'Read-Only Viewer'}
                    variant="teal"
                  />
                </span>
                <span className="sm:hidden">
                  <StatusBadge label={user?.is_demo ? 'Demo' : 'Viewer'} variant="teal" />
                </span>
              </>
            )}
            <button
              type="button"
              onClick={toggleTheme}
            aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
          >
            {theme === 'dark' ? (
              <>
                <Sun className="w-3.5 h-3.5 text-amber-400" />
                <span className="hidden sm:inline">Light</span>
              </>
            ) : (
              <>
                <Moon className="w-3.5 h-3.5 text-blue-600" />
                <span className="hidden sm:inline">Dark</span>
              </>
            )}
          </button>
          </div>
        </header>

        <main id="main-content" tabIndex={-1} className="flex-1 p-4 sm:p-6 max-w-[1600px] w-full mx-auto focus:outline-none">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
