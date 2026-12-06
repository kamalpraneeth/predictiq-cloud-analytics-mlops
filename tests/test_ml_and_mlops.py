"""ML training, forecasting, churn, segmentation, anomalies, MLflow, rollback & Evidently tests."""


def test_train_all_pipelines_mlflow_and_governance(client, admin_headers, analyst_headers):
    reg_before = client.get("/api/v1/models/registry", headers=analyst_headers).json()["runs"]
    existing_champ = next(
        (r for r in reg_before if r["task_type"] == "churn_prediction" and r["is_champion"]),
        None,
    )

    # 1. Churn prediction (LogReg, RF, XGBoost + ROC/PR/SHAP)
    ch_res = client.post(
        "/api/v1/training/run",
        headers=analyst_headers,
        json={"task_type": "churn_prediction", "run_async": False},
    )
    assert ch_res.status_code == 200
    ch_runs = ch_res.json()
    assert len(ch_runs) == 3
    if existing_champ is None:
        assert any(r["is_champion"] for r in ch_runs)
        orig_champ_id = next(r["id"] for r in ch_runs if r["is_champion"])
    else:
        assert not any(r["is_champion"] for r in ch_runs)
        orig_champ_id = existing_champ["id"]
    for r in ch_runs:
        assert r["metrics_json"]["roc_auc"] > 0.5
        assert "pr_auc" in r["metrics_json"]
        assert len(r["extra_payload_json"]["roc_curve"]) >= 2

    # Single & batch churn prediction
    single = client.post(
        "/api/v1/predictions/churn/single",
        headers=analyst_headers,
        json={
            "contract_type": "Month-to-Month",
            "tenure_months": 3,
            "monthly_charges": 210.0,
            "support_tickets": 6,
            "login_frequency_30d": 2,
            "payment_delay_days": 15,
            "auto_pay": False,
        },
    )
    assert single.status_code == 200
    assert 0.0 <= single.json()["churn_probability"] <= 1.0
    assert len(single.json()["top_shap_drivers"]) >= 1

    batch = client.post(
        "/api/v1/predictions/churn/batch",
        headers=analyst_headers,
        json={
            "records": [
                {"tenure_months": 2, "monthly_charges": 190.0},
                {"tenure_months": 48, "monthly_charges": 60.0, "contract_type": "Two Year"},
            ]
        },
    )
    assert batch.status_code == 200
    assert batch.json()["count"] == 2

    # Retraining when champion already exists MUST NOT auto-promote
    ch_retrain = client.post(
        "/api/v1/training/run",
        headers=analyst_headers,
        json={"task_type": "churn_prediction", "run_async": False},
    )
    assert ch_retrain.status_code == 200
    assert not any(r["is_champion"] for r in ch_retrain.json())

    # Admin promotes candidate then rolls back to original champion
    candidate_id = ch_retrain.json()[0]["id"]

    prom = client.post(
        f"/api/v1/models/{candidate_id}/promote",
        headers=admin_headers,
        json={"reason": "Test evaluation approval"},
    )
    assert prom.status_code == 200
    assert prom.json()["is_champion"] is True

    rb = client.post(
        f"/api/v1/models/{orig_champ_id}/rollback",
        headers=admin_headers,
        json={"reason": "Rollback verification"},
    )
    assert rb.status_code == 200
    assert rb.json()["is_champion"] is True
    assert rb.json()["rolled_back_from_id"] == candidate_id

    # 2. Sales forecasting (5 models + walk-forward + WAPE)
    fc_res = client.post(
        "/api/v1/training/run",
        headers=analyst_headers,
        json={"task_type": "sales_forecasting", "horizon_days": 14, "run_async": False},
    )
    assert fc_res.status_code == 200
    assert len(fc_res.json()) == 5
    fc_latest = client.get("/api/v1/predictions/latest/sales_forecasting", headers=analyst_headers)
    assert fc_latest.status_code == 200
    assert len(fc_latest.json()["predictions"]["future_forecast"]) == 14
    assert "1.96" in fc_latest.json()["summary"]["confidence_interval_method"]
    assert fc_latest.json()["summary"]["interval_is_approximate"] is True
    assert "empirical_interval_coverage_pct" in fc_latest.json()["summary"]
    assert 0.0 <= fc_latest.json()["summary"]["empirical_interval_coverage_pct"] <= 100.0
    assert "calibration_status" in fc_latest.json()["summary"]

    # 3. Customer segmentation (RFM + KMeans)
    seg_res = client.post(
        "/api/v1/training/run",
        headers=analyst_headers,
        json={"task_type": "customer_segmentation", "run_async": False},
    )
    assert seg_res.status_code == 200
    assert seg_res.json()[0]["metrics_json"]["silhouette_score"] > -1

    # 4. Anomaly detection (Isolation Forest)
    anom_res = client.post(
        "/api/v1/training/run",
        headers=analyst_headers,
        json={"task_type": "anomaly_detection", "contamination": 0.05, "run_async": False},
    )
    assert anom_res.status_code == 200
    assert anom_res.json()[0]["metrics_json"]["anomalies_detected"] >= 1

    # 5. Registry summary
    reg = client.get("/api/v1/models/registry", headers=analyst_headers)
    assert reg.status_code == 200
    assert len(reg.json()["runs"]) >= 10


def test_evidently_drift_and_simulated_shift(client, analyst_headers):
    baseline = client.post(
        "/api/v1/monitoring/run",
        headers=analyst_headers,
        json={"task_type": "customer_churn", "drift_threshold": 0.30, "simulate_shift": False},
    )
    assert baseline.status_code == 200
    assert baseline.json()["reference_rows"] > 0

    shifted = client.post(
        "/api/v1/monitoring/run",
        headers=analyst_headers,
        json={"task_type": "customer_churn", "drift_threshold": 0.30, "simulate_shift": True},
    )
    assert shifted.status_code == 200
    assert shifted.json()["dataset_drift_detected"] is True
    assert shifted.json()["retraining_recommended"] is True
    assert shifted.json()["avg_psi"] > 0.1

    reports = client.get("/api/v1/monitoring/reports", headers=analyst_headers)
    assert reports.status_code == 200
    assert len(reports.json()) >= 2

    missing_rep = client.get("/api/v1/monitoring/reports/999999", headers=analyst_headers)
    assert missing_rep.status_code == 404


def test_public_dataset_mappers_and_independent_anomaly_benchmark():
    import pandas as pd
    from data_engineering.public_datasets import (
        map_ibm_telco_to_churn_schema,
        map_uci_online_retail_to_sales_schema,
    )
    from ml_pipelines.anomaly import evaluate_independent_anomaly_benchmark

    telco_raw = pd.DataFrame(
        {
            "customerID": ["0001-A", "0002-B"],
            "tenure": [2, 36],
            "InternetService": ["Fiber optic", "DSL"],
            "Contract": ["Month-to-month", "Two year"],
            "PaymentMethod": ["Electronic check", "Bank transfer (automatic)"],
            "MonthlyCharges": [89.5, 45.0],
            "TotalCharges": ["179.0", "1620.0"],
            "TechSupport": ["No", "Yes"],
            "Churn": ["Yes", "No"],
        }
    )
    telco_mapped = map_ibm_telco_to_churn_schema(telco_raw)
    assert list(telco_mapped["churned"]) == [1, 0]
    assert bool(telco_mapped.loc[1, "auto_pay"]) is True

    uci_raw = pd.DataFrame(
        {
            "InvoiceNo": ["536365", "C536366", "536367"],
            "StockCode": ["85123A", "85123A", "84406B"],
            "Description": ["WHITE HANGING HEART", "CANCELLED ITEM", "CUPID HEARTS"],
            "Quantity": [6, -2, 8],
            "InvoiceDate": ["2010-12-01 08:26", "2010-12-01 08:28", "2010-12-02 09:00"],
            "UnitPrice": [2.55, 2.55, 3.00],
            "CustomerID": [17850.0, 17850.0, None],
            "Country": ["United Kingdom", "United Kingdom", "USA"],
        }
    )
    uci_mapped = map_uci_online_retail_to_sales_schema(uci_raw)
    assert len(uci_mapped) == 2  # cancelled negative invoice filtered out
    assert "cost" not in uci_mapped.columns  # wholesale unit cost never fabricated
    assert list(uci_mapped["region"]) == ["Europe", "North America"]

    bench = evaluate_independent_anomaly_benchmark()
    assert bench["roc_auc"] > 0.70
    assert bench["true_anomalies"] == 40


def test_async_training_job_and_validation_selection(client, analyst_headers):
    runs = client.get("/api/v1/training/runs", headers=analyst_headers)
    assert runs.status_code == 200
    assert any("val_roc_auc" in (r.get("metrics_json") or {}) for r in runs.json())

    bad_task = client.post(
        "/api/v1/training/run",
        headers=analyst_headers,
        json={"task_type": "invalid_task", "run_async": False},
    )
    assert bad_task.status_code == 422


def test_linear_shap_matches_shap_linear_explainer():
    import numpy as np
    import pandas as pd
    import shap
    from sklearn.compose import ColumnTransformer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler
    from ml_pipelines.explainability import compute_global_shap_importance, compute_local_shap_drivers

    rng = np.random.default_rng(7)
    n = 60
    X_df = pd.DataFrame(
        {
            "contract_type": rng.choice(["Month-to-Month", "One Year", "Two Year"], size=n),
            "tenure_months": rng.integers(1, 60, size=n).astype(float),
            "monthly_charges": rng.uniform(30.0, 220.0, size=n),
            "auto_pay": rng.choice([0, 1], size=n).astype(float),
        }
    )
    y = ((X_df["contract_type"] == "Month-to-Month").astype(int) + (X_df["monthly_charges"] > 140).astype(int) > 0).astype(int)

    pre = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore"), ["contract_type"]),
            ("num", StandardScaler(), ["tenure_months", "monthly_charges", "auto_pay"]),
        ]
    )
    pipe = Pipeline([("pre", pre), ("clf", LogisticRegression(max_iter=500, random_state=7))])
    pipe.fit(X_df, y)

    X_tx = pipe.named_steps["pre"].transform(X_df)
    if hasattr(X_tx, "toarray"):
        X_tx = X_tx.toarray()
    X_tx = np.asarray(X_tx, dtype=float)
    names = list(pipe.named_steps["pre"].get_feature_names_out())

    # Local zero-baseline exact match against shap.LinearExplainer
    explainer_zero = shap.LinearExplainer(pipe.named_steps["clf"], np.zeros((1, X_tx.shape[1])), feature_perturbation="interventional")
    ref_local = np.asarray(explainer_zero.shap_values(X_tx[:1]))[0]
    local_drivers = compute_local_shap_drivers(pipe.named_steps["clf"], X_tx[:1], names, top_k=len(names))[0]
    local_map = {d["feature"]: d["shap_value"] for d in local_drivers}
    for feat, expected_val in zip(names, ref_local):
        assert np.isclose(local_map[feat], round(float(expected_val), 4), atol=1e-4)

    # Global mean-centered importance match against shap.LinearExplainer(clf, X_tx)
    explainer_bg = shap.LinearExplainer(pipe.named_steps["clf"], X_tx, feature_perturbation="interventional")
    ref_global = np.abs(np.asarray(explainer_bg.shap_values(X_tx))).mean(axis=0)
    global_res = compute_global_shap_importance(pipe.named_steps["clf"], X_tx, names, max_samples=n)
    global_map = {d["feature"]: d["shap_mean_abs"] for d in global_res["features"]}
    for feat, expected_val in zip(names, ref_global):
        assert np.isclose(global_map[feat], round(float(expected_val), 5), atol=1e-4)
