import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Eye, Lock, Mail, Sparkles, User as UserIcon } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { ErrorBanner } from '../components/ui/Primitives';

interface PublicAuthConfig {
  public_demo_enabled: boolean;
  dev_accounts_enabled: boolean;
  self_registration_enabled?: boolean;
  environment: string;
  self_registration_role: string;
}

const DEMO_ACCOUNTS = import.meta.env.DEV
  ? [
      {
        label: 'Admin Demo',
        email: 'admin@predictiq.ai',
        password: 'PredictIQ#Admin2026',
        role: 'Full RBAC + Registry',
      },
      {
        label: 'Analyst Demo',
        email: 'analyst@predictiq.ai',
        password: 'PredictIQ#Analyst2026',
        role: 'ETL + ML Training',
      },
      {
        label: 'Viewer Demo',
        email: 'viewer@predictiq.ai',
        password: 'PredictIQ#Viewer2026',
        role: 'Read-Only BI',
      },
    ]
  : [];

export const LoginPage: React.FC = () => {
  const { login, loginDemo, register } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();

  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [publicConfig, setPublicConfig] = useState<PublicAuthConfig>({
    public_demo_enabled: true,
    dev_accounts_enabled: import.meta.env.DEV,
    self_registration_enabled: import.meta.env.DEV,
    environment: import.meta.env.DEV ? 'development' : 'production',
    self_registration_role: import.meta.env.DEV ? 'analyst' : 'viewer',
  });

  useEffect(() => {
    let active = true;
    apiRequest<PublicAuthConfig>('/auth/public-config')
      .then((cfg) => {
        if (!active) return;
        setPublicConfig(cfg);
        if (cfg.self_registration_enabled === false) {
          setMode('login');
        }
      })
      .catch(() => {
        // Keep safe defaults when config endpoint is unreachable during offline test rendering
      });
    return () => {
      active = false;
    };
  }, []);

  const canSelfRegister = publicConfig.self_registration_enabled ?? import.meta.env.DEV;

  const handleExploreDemo = async () => {
    setError(null);
    setSubmitting(true);
    try {
      await loginDemo();
      navigate('/');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to start demonstration session.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await login(email, password);
      } else {
        await register(fullName, email, password);
      }
      navigate('/');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDemoLogin = async (demoEmail: string, demoPassword: string) => {
    setError(null);
    setSubmitting(true);
    try {
      await login(demoEmail, demoPassword);
      navigate('/');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Demo login failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col justify-center items-center px-4 py-10 bg-slate-50 dark:bg-slate-950">
      <div className="w-full max-w-md">
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-blue-600 to-teal-500 flex items-center justify-center text-white shadow-md">
              <Sparkles className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-slate-900 dark:text-white">
                PredictIQ
              </h1>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Enterprise Predictive Analytics & Cloud Intelligence Platform
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={toggleTheme}
            className="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-800 text-xs font-medium text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-900"
          >
            {theme === 'dark' ? 'Light Mode' : 'Dark Mode'}
          </button>
        </div>

        <p className="text-xs text-slate-600 dark:text-slate-400 mb-4 leading-relaxed">
          Transform business data into actionable intelligence through predictive analytics, machine learning, business intelligence and AI-powered insights.
        </p>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-2xl p-6 shadow-xl">
          {canSelfRegister ? (
            <div className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-slate-100 dark:bg-slate-800 mb-6">
              <button
                type="button"
                onClick={() => {
                  setMode('login');
                  setError(null);
                }}
                className={`py-2 text-sm font-medium rounded-lg transition-colors ${
                  mode === 'login'
                    ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-sm'
                    : 'text-slate-500 dark:text-slate-400'
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode('register');
                  setError(null);
                }}
                className={`py-2 text-sm font-medium rounded-lg transition-colors ${
                  mode === 'register'
                    ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-sm'
                    : 'text-slate-500 dark:text-slate-400'
                }`}
              >
                Create Account
              </button>
            </div>
          ) : (
            <div className="mb-5">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Workspace Sign In</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                Sign in with your organization credentials or explore the interactive demo.
              </p>
            </div>
          )}

          {error && (
            <div className="mb-4">
              <ErrorBanner message={error} />
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'register' && (
              <div>
                <label
                  htmlFor="full-name"
                  className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5"
                >
                  Full Name
                </label>
                <div className="relative">
                  <UserIcon className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    id="full-name"
                    type="text"
                    required
                    minLength={2}
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Enter your full name"
                    className="w-full pl-9 pr-3 py-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                </div>
              </div>
            )}

            <div>
              <label
                htmlFor="email"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5"
              >
                Work Email
              </label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  id="email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="Enter your work email"
                  className="w-full pl-9 pr-3 py-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="password"
                className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5"
              >
                Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  id="password"
                  type="password"
                  required
                  minLength={mode === 'register' ? 8 : 1}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={mode === 'register' ? 'Minimum 8 characters' : 'Enter password'}
                  className="w-full pl-9 pr-3 py-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 px-4 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-sm font-semibold transition-colors shadow-sm"
            >
              {submitting
                ? 'Authenticating...'
                : mode === 'login'
                  ? 'Sign In to Workspace'
                  : 'Register & Enter Workspace'}
            </button>
          </form>

          {publicConfig.public_demo_enabled && (
            <div className="mt-5 p-4 rounded-xl border border-teal-200 dark:border-teal-800/70 bg-gradient-to-br from-teal-50/80 to-blue-50/70 dark:from-teal-950/40 dark:to-blue-950/30">
              <div className="flex items-center justify-between gap-2 mb-1.5">
                <span className="text-xs font-bold text-slate-900 dark:text-white flex items-center gap-1.5">
                  <Eye className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />
                  Interactive Product Demo
                </span>
                <span className="text-[10px] font-semibold uppercase tracking-wide px-2 py-0.5 rounded-full bg-teal-600/15 text-teal-700 dark:text-teal-300">
                  Read-Only · Synthetic Data
                </span>
              </div>
              <p className="text-[11px] text-slate-600 dark:text-slate-300 mb-3 leading-relaxed">
                Explore Executive, Sales &amp; Customer BI, Churn + SHAP scoring, Sales Forecasts, Segmentation, Anomalies, Registry, Monitoring, AI Assistant, and Power BI{' '}
                <code className="font-mono">.pbix</code> + captures with zero credentials.
              </p>
              <button
                type="button"
                disabled={submitting}
                onClick={handleExploreDemo}
                className="w-full py-2.5 px-4 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-60 text-white text-sm font-semibold transition-colors shadow-sm flex items-center justify-center gap-2"
              >
                <Sparkles className="w-4 h-4" />
                Explore Demo
              </button>
            </div>
          )}

          {import.meta.env.DEV && publicConfig.dev_accounts_enabled && DEMO_ACCOUNTS.length > 0 && (
            <div className="mt-6 pt-5 border-t border-slate-200 dark:border-slate-800">
              <p className="text-xs font-medium text-slate-500 dark:text-slate-400 mb-3">
                Local Demonstration Accounts (Development Mode Only · Argon2 + JWT)
              </p>
              <div className="space-y-2">
                {DEMO_ACCOUNTS.map((acc) => (
                  <button
                    key={acc.email}
                    type="button"
                    disabled={submitting}
                    onClick={() => handleDemoLogin(acc.email, acc.password)}
                    className="w-full flex items-center justify-between px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-800 hover:border-blue-400 dark:hover:border-blue-500 hover:bg-blue-50/40 dark:hover:bg-blue-950/30 text-left transition-colors"
                  >
                    <div>
                      <p className="text-xs font-semibold text-slate-800 dark:text-slate-200">
                        {acc.label}
                      </p>
                      <p className="text-[11px] text-slate-500 dark:text-slate-400">
                        {acc.email}
                      </p>
                    </div>
                    <span className="text-[11px] font-medium text-teal-600 dark:text-teal-400">
                      {acc.role}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
