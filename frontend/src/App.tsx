import React, { Suspense, lazy } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ThemeProvider } from './context/ThemeContext';
import { AppShell } from './components/layout/AppShell';
import { LoadingState } from './components/ui/Primitives';
import { LoginPage } from './pages/LoginPage';

const ExecutiveDashboardPage = lazy(() =>
  import('./pages/ExecutiveDashboardPage').then((m) => ({ default: m.ExecutiveDashboardPage }))
);

const DatasetsPage = lazy(() =>
  import('./pages/DatasetsPage').then((m) => ({ default: m.DatasetsPage }))
);
const EtlPipelinesPage = lazy(() =>
  import('./pages/EtlPipelinesPage').then((m) => ({ default: m.EtlPipelinesPage }))
);
const SalesAnalyticsPage = lazy(() =>
  import('./pages/SalesAnalyticsPage').then((m) => ({ default: m.SalesAnalyticsPage }))
);
const CustomerAnalyticsPage = lazy(() =>
  import('./pages/CustomerAnalyticsPage').then((m) => ({ default: m.CustomerAnalyticsPage }))
);
const ChurnPredictionPage = lazy(() =>
  import('./pages/ChurnPredictionPage').then((m) => ({ default: m.ChurnPredictionPage }))
);
const SalesForecastingPage = lazy(() =>
  import('./pages/SalesForecastingPage').then((m) => ({ default: m.SalesForecastingPage }))
);
const SegmentationPage = lazy(() =>
  import('./pages/SegmentationPage').then((m) => ({ default: m.SegmentationPage }))
);
const AnomalyDetectionPage = lazy(() =>
  import('./pages/AnomalyDetectionPage').then((m) => ({ default: m.AnomalyDetectionPage }))
);
const ModelTrainingPage = lazy(() =>
  import('./pages/ModelTrainingPage').then((m) => ({ default: m.ModelTrainingPage }))
);
const ModelRegistryPage = lazy(() =>
  import('./pages/ModelRegistryPage').then((m) => ({ default: m.ModelRegistryPage }))
);
const ModelMonitoringPage = lazy(() =>
  import('./pages/ModelMonitoringPage').then((m) => ({ default: m.ModelMonitoringPage }))
);
const AssistantPage = lazy(() =>
  import('./pages/AssistantPage').then((m) => ({ default: m.AssistantPage }))
);
const ReportsPage = lazy(() =>
  import('./pages/ReportsPage').then((m) => ({ default: m.ReportsPage }))
);
const SystemHealthPage = lazy(() =>
  import('./pages/SystemHealthPage').then((m) => ({ default: m.SystemHealthPage }))
);
const SettingsPage = lazy(() =>
  import('./pages/SettingsPage').then((m) => ({ default: m.SettingsPage }))
);

const LazyPage: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <Suspense fallback={<LoadingState label="Loading module..." />}>{children}</Suspense>
);

const ProtectedRoute: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, isLoading } = useAuth();
  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-slate-950">
        <LoadingState label="Restoring PredictIQ session..." />
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
};

export const AppRoutes: React.FC = () => (
  <Routes>
    <Route path="/login" element={<LoginPage />} />
    <Route
      path="/"
      element={
        <ProtectedRoute>
          <AppShell />
        </ProtectedRoute>
      }
    >
      <Route index element={<LazyPage><ExecutiveDashboardPage /></LazyPage>} />
      <Route path="datasets" element={<LazyPage><DatasetsPage /></LazyPage>} />
      <Route path="etl" element={<LazyPage><EtlPipelinesPage /></LazyPage>} />
      <Route path="analytics/sales" element={<LazyPage><SalesAnalyticsPage /></LazyPage>} />
      <Route path="analytics/customers" element={<LazyPage><CustomerAnalyticsPage /></LazyPage>} />
      <Route path="churn" element={<LazyPage><ChurnPredictionPage /></LazyPage>} />
      <Route path="forecasting" element={<LazyPage><SalesForecastingPage /></LazyPage>} />
      <Route path="segmentation" element={<LazyPage><SegmentationPage /></LazyPage>} />
      <Route path="anomalies" element={<LazyPage><AnomalyDetectionPage /></LazyPage>} />
      <Route path="training" element={<LazyPage><ModelTrainingPage /></LazyPage>} />
      <Route path="registry" element={<LazyPage><ModelRegistryPage /></LazyPage>} />
      <Route path="monitoring" element={<LazyPage><ModelMonitoringPage /></LazyPage>} />
      <Route path="assistant" element={<LazyPage><AssistantPage /></LazyPage>} />
      <Route path="reports" element={<LazyPage><ReportsPage /></LazyPage>} />
      <Route path="system-health" element={<LazyPage><SystemHealthPage /></LazyPage>} />
      <Route path="settings" element={<LazyPage><SettingsPage /></LazyPage>} />
    </Route>
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes>
);

export const App: React.FC = () => (
  <ThemeProvider>
    <AuthProvider>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </AuthProvider>
  </ThemeProvider>
);

export default App;
