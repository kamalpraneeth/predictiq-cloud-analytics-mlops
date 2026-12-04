// =============================================================================
// PredictIQ Power Query (M Language) Scripts for Power BI Desktop
// Mode A: Direct PostgreSQL Connection
// Mode B: Local Exported CSV/Excel Star Schema Folder Refresh
// =============================================================================

// --- 1. Mode A: PostgreSQL Fact Sales Query ---
let
    Source = PostgreSQL.Database("localhost:5432", "predictiq"),
    public_vw_pbi_fact_sales = Source{[Schema="public",Item="vw_pbi_fact_sales"]}[Data],
    TypedColumns = Table.TransformColumnTypes(public_vw_pbi_fact_sales, {
        {"sales_key", Int64.Type},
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


// --- 2. Mode B: CSV Export Loader (fact_sales.csv) ---
let
    // Update Parameter: ExportFolderPath = "C:\Users\...\predictiq-cloud-analytics-mlops\powerbi\sample_data"
    Source = Csv.Document(File.Contents(ExportFolderPath & "\fact_sales.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedTable = Table.TransformColumnTypes(PromotedHeaders, {
        {"sales_key", Int64.Type},
        {"order_id", type text},
        {"date_key", Int64.Type},
        {"customer_key", Int64.Type},
        {"product_key", Int64.Type},
        {"region_key", Int64.Type},
        {"quantity", Int64.Type},
        {"unit_price", type number},
        {"discount_pct", type number},
        {"revenue", type number},
        {"cost", type number},
        {"profit", type number},
        {"payment_method", type text},
        {"is_outlier", type logical},
        {"is_synthetic", type logical}
    }),
    CleanedText = Table.TransformColumns(TypedTable, {{"payment_method", Text.Trim, type text}}),
    RemovedDuplicates = Table.Distinct(CleanedText, {"order_id"})
in
    RemovedDuplicates


// --- 3. Dimension Date Loader (dim_date.csv) ---
let
    Source = Csv.Document(File.Contents(ExportFolderPath & "\dim_date.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedDate = Table.TransformColumnTypes(PromotedHeaders, {
        {"date_key", Int64.Type},
        {"full_date", type date},
        {"year", Int64.Type},
        {"quarter", Int64.Type},
        {"month", Int64.Type},
        {"month_name", type text},
        {"is_weekend", type logical}
    })
in
    TypedDate


// --- 4. ML Forecast Predictions Loader (fact_sales_forecasts.csv) ---
let
    Source = Csv.Document(File.Contents(ExportFolderPath & "\fact_sales_forecasts.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    TypedForecast = Table.TransformColumnTypes(PromotedHeaders, {
        {"date", type date},
        {"predicted_revenue", Currency.Type},
        {"lower_bound", Currency.Type},
        {"upper_bound", Currency.Type}
    })
in
    TypedForecast
