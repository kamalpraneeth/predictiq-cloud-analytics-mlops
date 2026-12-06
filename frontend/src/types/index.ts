export type UserRole = 'admin' | 'analyst' | 'viewer';

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  organization_id?: number | null;
  workspace_id?: number | null;
  organization_name?: string | null;
  workspace_name?: string | null;
  is_active: boolean;
  email_verified?: boolean;
  is_demo?: boolean;
  created_at: string;
  last_login_at?: string | null;
}

export interface TokenResponse {
  access_token: string;
  refresh_token?: string | null;
  session_id?: string | null;
  token_type: string;
  expires_in_minutes: number;
  user: User;
}

export interface ActivityLog {
  id: number;
  user_id?: number | null;
  user_email?: string | null;
  action: string;
  category: string;
  description: string;
  metadata_json?: Record<string, unknown> | null;
  created_at: string;
}

export interface QualityReport {
  overall_score: number;
  completeness_score: number;
  uniqueness_score: number;
  validity_score: number;
  consistency_score: number;
  missing_cells: number;
  missing_pct: number;
  duplicate_rows: number;
  duplicate_pct: number;
  outlier_count: number;
  outlier_pct: number;
  type_issues: string[];
  schema_errors: string[];
  column_stats: Array<{
    column: string;
    dtype: string;
    missing_count: number;
    missing_pct: number;
    unique_count: number;
  }>;
  formula_notes: string;
}

export interface DatasetItem {
  id: number;
  name: string;
  dataset_type: string;
  source_type: string;
  is_synthetic: boolean;
  version: string;
  parent_dataset_id?: number | null;
  original_filename: string;
  file_format: string;
  row_count: number;
  column_count: number;
  file_size_bytes: number;
  quality_score?: number | null;
  quality_report_json?: QualityReport | null;
  schema_columns_json?: Array<{ name: string; dtype: string }> | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface DatasetPreviewOut {
  dataset_id: number;
  name: string;
  version_tag: string;
  is_synthetic: boolean;
  version: string;
  columns: string[];
  rows: Array<Record<string, unknown>>;
  total_rows: number;
}

export interface ETLRunItem {
  id: number;
  dataset_id: number;
  dataset_name?: string;
  trigger_mode: string;
  load_mode: string;
  status: string;
  rows_in: number;
  rows_out: number;
  rows_inserted: number;
  duplicates_removed: number;
  missing_imputed: number;
  outliers_flagged: number;
  retry_count: number;
  features_engineered?: string[] | null;
  quality_score_before?: number | null;
  quality_score_after?: number | null;
  duration_ms?: number | null;
  lineage_json?: Record<string, unknown> | null;
  steps_log_json?: Array<{ step: string; status: string; detail: string }> | null;
  error_message?: string | null;
  started_at: string;
  completed_at?: string | null;
}

export interface MLModelRunItem {
  id: number;
  job_id: string;
  task_type: string;
  algorithm: string;
  dataset_id?: number | null;
  dataset_version?: string | null;
  status: string;
  progress_pct: number;
  mlflow_run_id?: string | null;
  mlflow_experiment_id?: string | null;
  artifact_path?: string | null;
  hyperparameters_json?: Record<string, unknown> | null;
  metrics_json?: Record<string, number | null> | null;
  primary_metric_name: string;
  primary_metric_value?: number | null;
  feature_importance_json?: {
    features?: Array<{ feature: string; importance: number; shap_mean_abs?: number }>;
    shap_method?: string;
    note?: string;
  } | null;
  extra_payload_json?: Record<string, unknown> | null;
  is_champion: boolean;
  model_version?: string | null;
  rolled_back_from_id?: number | null;
  training_duration_sec?: number | null;
  error_message?: string | null;
  created_at: string;
  completed_at?: string | null;
}

export interface MonitoringReportItem {
  id: number;
  task_type: string;
  model_run_id?: number | null;
  reference_rows: number;
  current_rows: number;
  dataset_drift_detected: boolean;
  drifted_features_count: number;
  total_features_count: number;
  drift_share: number;
  drift_threshold: number;
  avg_psi: number;
  retraining_recommended: boolean;
  recommendation_reason: string;
  feature_drift_json: Record<
    string,
    {
      drift_detected: boolean;
      stattest_name: string;
      drift_score: number;
      psi?: number;
      wasserstein?: number;
      threshold: number;
    }
  >;
  prediction_drift_json?: Record<string, unknown> | null;
  performance_summary_json?: Record<string, unknown> | null;
  created_at: string;
}
