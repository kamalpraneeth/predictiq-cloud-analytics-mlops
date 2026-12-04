import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ThemeProvider } from './context/ThemeContext';
import { AppShell } from './components/layout/AppShell';
import { LoadingState } from './components/ui/Primitives';
import { LoginPage } from './pages/LoginPage';
import { ExecutiveDashboardPage } from './pages/ExecutiveDashboardPage';
import { DatasetsPage } from './pages/DatasetsPage';
import { EtlPipelinesPage } from './pages/EtlPipelinesPage';
import { SalesAnalyticsPage } from './pages/SalesAnalyticsPage';
import { CustomerAnalyticsPage } from './pages/CustomerAnalyticsPage';
import { ChurnPredictionPage } from './pages/ChurnPredictionPage';
import { SalesForecastingPage } from './pages/SalesForecastingPage';
import { SegmentationPage } from './pages/SegmentationPage';
import { AnomalyDetectionPage } from './pages/AnomalyDetectionPage';
import { ModelTrainingPage } from './pages/ModelTrainingPage';
import { ModelRegistryPage } from './pages/ModelRegistryPage';
import { ModelMonitoringPage } from './pages/ModelMonitoringPage';
import { AssistantPage } from './pages/AssistantPage';
import { ReportsPage } from './pages/ReportsPage';
import { SystemHealthPage } from './pages/SystemHealthPage';
import { SettingsPage } from './pages/SettingsPage';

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
      <Route index element={<ExecutiveDashboardPage />} />
      <Route path="datasets" element={<DatasetsPage />} />
      <Route path="etl" element={<EtlPipelinesPage />} />
      <Route path="analytics/sales" element={<SalesAnalyticsPage />} />
      <Route path="analytics/customers" element={<CustomerAnalyticsPage />} />
      <Route path="churn" element={<ChurnPredictionPage />} />
      <Route path="forecasting" element={<SalesForecastingPage />} />
      <Route path="segmentation" element={<SegmentationPage />} />
      <Route path="anomalies" element={<AnomalyDetectionPage />} />
      <Route path="training" element={<ModelTrainingPage />} />
      <Route path="registry" element={<ModelRegistryPage />} />
      <Route path="monitoring" element={<ModelMonitoringPage />} />
      <Route path="assistant" element={<AssistantPage />} />
      <Route path="reports" element={<ReportsPage />} />
      <Route path="system-health" element={<SystemHealthPage />} />
      <Route path="settings" element={<SettingsPage />} />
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
