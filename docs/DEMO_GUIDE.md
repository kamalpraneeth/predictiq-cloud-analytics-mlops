# PredictIQ 5-Minute Interactive Demo Script

Use this walkthrough script for live product demonstrations, stakeholder walkthroughs, and QA sign-off.

## Demo Environment Startup (Windows Local)

```powershell
# Terminal 1: Start FastAPI backend on port 8000
Set-Location backend
..\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000

# Terminal 2: Start Vite frontend on port 5173
Set-Location frontend
npm run dev
```

Open http://localhost:5173 in your browser.

---

## Walkthrough Sequence

1. **Authentication & RBAC (`/login`)**
   - Point out Argon2id hashing + HS256 JWT + RBAC (`admin`, `analyst`, `viewer`).
   - Click **Admin Demo** to authenticate immediately (`admin@predictiq.ai`).

2. **Executive Overview (`/`)**
   - Demonstrate live KPI aggregation directly from the dimensional Star Schema (`fact_sales`, `dim_date`, `dim_product`, `dim_region`, `dim_customer`).
   - Toggle **Region** and **Category** filters to watch KPIs, monthly trends, and product rankings recompute live.
   - Toggle **Light / Dark mode** in the top bar.

3. **Data Engineering & Pandera Quality (`/datasets` & `/etl`)**
   - Inspect versioned synthetic datasets (`[SYNTHETIC DEMO]` clearly badged) and real Pandera quality scores.
   - Show duplicate removal, median imputation, and **idempotent incremental loading** into `fact_sales`.

4. **BI Warehouse SQL & Statistical EDA (`/analytics/sales` & `/analytics/customers`)**
   - Open the SQL Warehouse tab to demonstrate running-total CTEs, 3-month moving averages, dense regional rankings, and cohort retention queries.
   - Highlight SciPy Mann-Whitney U and Pearson correlation hypothesis tests.

5. **Predictive ML & SHAP Explainability (`/churn`, `/forecasting`, `/segmentation`, `/anomalies`)**
   - Compare LogisticRegression, RandomForest, and XGBoost via ROC/PR curves and validation-tuned thresholds on `/churn`.
   - Submit a live **Single Customer Churn Prediction** to display top SHAP drivers and an actionable retention recommendation.
   - Inspect 5-model walk-forward time-series comparison (SeasonalNaive baseline -> XGBoost/Ridge/RF) and 30-day revenue forecast on `/forecasting`.
   - View RFM K-Means clusters & Silhouette Curve on `/segmentation`, plus Isolation Forest flagged anomalies on `/anomalies`.

6. **MLOps Governance & Evidently Monitoring (`/training`, `/registry`, `/monitoring`)**
   - Show MLflow run IDs, model versions, manual Champion promotion, and **1-click Rollback** audit trail.
   - Trigger **Simulate Distribution Shift** on `/monitoring` to verify Evidently AI `DataDriftPreset` + PSI + KS + Wasserstein detect shift and recommend retraining.

7. **Grounded AI Assistant & Power BI Exports (`/assistant`, `/reports`, `/system-health`)**
   - Ask `"Which region generates the highest revenue?"` in `/assistant` — show exact grounded numbers + SQL/ML source breakdown without fabrication.
   - Download **Power BI Star-Schema ZIP / Excel** or **Executive PDF Report** on `/reports`.
   - Visit `/system-health` to inspect database health, active scheduler jobs, and Prometheus `/api/v1/metrics`.
