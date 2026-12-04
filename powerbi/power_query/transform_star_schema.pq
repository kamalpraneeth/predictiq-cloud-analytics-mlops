// =============================================================================
// PredictIQ Power Query (M Language) Scripts for Power BI Desktop
// Mode A: Direct PostgreSQL Connection (vw_pbi_* views)
// Mode B: Local Exported CSV Star Schema Folder Refresh (powerbi/sample_data)
// =============================================================================

// --- Parameter: ExportFolderPath ---
// "C:\Users\<user>\...\predictiq-cloud-analytics-mlops\powerbi\sample_data" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]

// --- 1. Mode A: PostgreSQL Fact Sales Query ---
let
    Source = PostgreSQL.Database("localhost:5432", "predictiq"),
    public_vw_pbi_fact_sales = Source{[Schema="public",Item="vw_pbi_fact_sales"]}[Data],
    TypedColumns = Table.TransformColumnTypes(public_vw_pbi_fact_sales, {
        {"sales_key", Int64.Type},
        {"dataset_id", Int64.Type},
        {"order_id", type text},
        {"date_key", Int64.Type},
        {"customer_key", Int64.Type},
        {"product_key", Int64.Type},
        {"region_key", Int64.Type},
        {"quantity", Int64.Type},
        {"unit_price", Currency.Type},
        {"discount_pct", type number},
        {"revenue", Currency.Type},
        {"cost", Currency.Type},
        {"profit", Currency.Type},
        {"payment_method", type text},
        {"is_outlier", type logical},
        {"is_synthetic", type logical}
    }),
    FilteredValidOrders = Table.SelectRows(TypedColumns, each [order_id] <> null and [revenue] >= 0)
in
    FilteredValidOrders


// --- 2. Mode B: CSV Export Loaders (All 10 Semantic Model Tables) ---

// 2a. dim_date.csv
let
    Source = Csv.Document(File.Contents(ExportFolderPath & "\dim_date.csv"), [Delimiter=",", Columns=12, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promoted, {
        {"date_key", Int64.Type}, {"full_date", type date}, {"year", Int64.Type},
        {"quarter", Int64.Type}, {"month", Int64.Type}, {"month_name", type text},
        {"week_of_year", Int64.Type}, {"day_of_month", Int64.Type}, {"day_of_week", Int64.Type},
        {"day_name", type text}, {"is_weekend", type logical}, {"is_month_end", type logical}
    })
in
    Typed

// 2b. dim_region.csv
let
    Source = Csv.Document(File.Contents(ExportFolderPath & "\dim_region.csv"), [Delimiter=",", Columns=3, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promoted, {{"region_key", Int64.Type}, {"region_name", type text}, {"market_tier", type text}})
in
    Typed

// 2c. dim_product.csv
let
    Source = Csv.Document(File.Contents(ExportFolderPath & "\dim_product.csv"), [Delimiter=",", Columns=6, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promoted, {
        {"product_key", Int64.Type}, {"product_id", type text}, {"product_name", type text},
        {"category", type text}, {"standard_unit_price", type number}, {"standard_unit_cost", type number}
    })
in
    Typed

// 2d. dim_customer.csv
let
    Source = Csv.Document(File.Contents(ExportFolderPath & "\dim_customer.csv"), [Delimiter=",", Columns=8, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promoted, {
        {"customer_key", Int64.Type}, {"customer_id", type text}, {"region_key", Int64.Type},
        {"plan_tier", type text}, {"contract_type", type text}, {"rfm_segment", type text},
        {"churn_risk_tier", type text}, {"is_synthetic", type logical}
    })
in
    Typed

// 2e. fact_sales.csv
let
    Source = Csv.Document(File.Contents(ExportFolderPath & "\fact_sales.csv"), [Delimiter=",", Columns=16, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promoted, {
        {"sales_key", Int64.Type}, {"dataset_id", Int64.Type}, {"order_id", type text},
        {"date_key", Int64.Type}, {"customer_key", Int64.Type}, {"product_key", Int64.Type},
        {"region_key", Int64.Type}, {"quantity", Int64.Type}, {"unit_price", type number},
        {"discount_pct", type number}, {"revenue", type number}, {"cost", type number},
        {"profit", type number}, {"payment_method", type text}, {"is_outlier", type logical},
        {"is_synthetic", type logical}
    })
in
    Typed

// 2f. fact_churn_predictions.csv
let
    Source = Csv.Document(File.Contents(ExportFolderPath & "\fact_churn_predictions.csv"), [Delimiter=",", Columns=12, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promoted, {
        {"customer_id", type text}, {"region", type text}, {"plan_tier", type text},
        {"contract_type", type text}, {"payment_method", type text}, {"tenure_months", Int64.Type},
        {"monthly_charges", type number}, {"total_charges", type number}, {"support_tickets", Int64.Type},
        {"predicted_churn_prob", type number}, {"risk_tier", type text}, {"is_synthetic", type logical}
    })
in
    Typed

// 2g. fact_sales_forecasts.csv
let
    Source = Csv.Document(File.Contents(ExportFolderPath & "\fact_sales_forecasts.csv"), [Delimiter=",", Columns=4, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promoted, {
        {"date", type date}, {"predicted_revenue", type number},
        {"lower_bound", type number}, {"upper_bound", type number}
    })
in
    Typed

// 2h. fact_customer_segments.csv
let
    Source = Csv.Document(File.Contents(ExportFolderPath & "\fact_customer_segments.csv"), [Delimiter=",", Columns=7, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promoted, {
        {"customer_id", type text}, {"recency_days", Int64.Type}, {"frequency", Int64.Type},
        {"monetary", type number}, {"primary_region", type text}, {"cluster_id", Int64.Type},
        {"segment_name", type text}
    })
in
    Typed

// 2i. fact_anomalies.csv
let
    Source = Csv.Document(File.Contents(ExportFolderPath & "\fact_anomalies.csv"), [Delimiter=",", Columns=10, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promoted, {
        {"transaction_id", type text}, {"timestamp", type text}, {"customer_id", type text},
        {"category", type text}, {"region", type text}, {"amount", type number},
        {"quantity", Int64.Type}, {"anomaly_score", type number}, {"is_anomaly", type logical},
        {"is_synthetic", type logical}
    })
in
    Typed

// 2j. fact_ml_models.csv
let
    Source = Csv.Document(File.Contents(ExportFolderPath & "\fact_ml_models.csv"), [Delimiter=",", Columns=11, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Promoted, {
        {"run_id", Int64.Type}, {"task_type", type text}, {"algorithm", type text},
        {"model_version", type text}, {"dataset_version", type text}, {"is_champion", type logical},
        {"primary_metric_name", type text}, {"primary_metric_value", type number},
        {"mlflow_run_id", type text}, {"completed_at", type text}, {"prediction_timestamp", type text}
    })
in
    Typed
