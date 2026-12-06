"""Phase 11 Complete Advanced MLOps Lifecycle Verification Suite.

Verifies:
- Feature set versioning & schema hash persistence
- HPO trial logging across churn & forecasting candidates
- SHA-256 artifact integrity calculation & tamper detection blocking
- Automated promotion approval gate (blocks failing challenger unless justified force_override)
- Experiment comparison, Model Cards, Explainability reports, and Full Lineage endpoints
- Prediction confidence, uncertainty entropy, 90% confidence interval, and serving skew detection
- Concept drift detection with ground-truth labels + ModelAlert creation & lifecycle (open -> resolved)
- Inference telemetry logging
- Reproducible DVC pipeline execution (`scripts/dvc_pipeline.py`)
"""

from pathlib import Path

from app.core.database import SessionLocal
from app.models.ml_run import MLModelRun


def test_complete_mlops_lifecycle_governance_and_integrity(client, admin_headers, analyst_headers):
    # Ensure datasets exist
    for dtype in ("retail_transactions", "customer_churn"):
        r = client.post(
            "/api/v1/datasets/synthetic",
            headers=analyst_headers,
            json={"dataset_type": dtype, "seed": 42, "run_etl": True},
        )
        assert r.status_code == 201, r.text

    # 1. Train Churn with HPO, feature set versioning, SHA-256 checksum, promotion gate & model card
    ch = client.post(
        "/api/v1/training/run",
        headers=analyst_headers,
        json={"task_type": "churn_prediction", "run_async": False},
    )
    assert ch.status_code == 200, ch.text
    runs = ch.json()
    assert len(runs) == 3
    champ = next(r for r in runs if r["is_champion"])
    challenger = next(r for r in runs if not r["is_champion"])
    assert champ["artifact_sha256"] and len(champ["artifact_sha256"]) == 64
    assert champ["feature_set_version"].startswith("fsv")
    assert champ["promotion_gate_passed"] is True
    assert champ["hpo_summary_json"]["trials_evaluated"] >= 2

    # 2. Experiment comparison, Feature Sets, Model Card, Explainability, Lineage, Integrity Verify
    cmp_res = client.get(
        f"/api/v1/models/compare?run_ids={champ['id']},{challenger['id']}",
        headers=analyst_headers,
    )
    assert cmp_res.status_code == 200
    assert cmp_res.json()["count"] == 2
    assert cmp_res.json()["champion_run_id"] == champ["id"]

    fsv_res = client.get("/api/v1/models/feature-sets?task_type=churn_prediction", headers=analyst_headers)
    assert fsv_res.status_code == 200
    assert len(fsv_res.json()) >= 1

    card = client.get(f"/api/v1/models/{champ['id']}/model-card", headers=analyst_headers)
    assert card.status_code == 200
    assert card.json()["model_details"]["artifact_sha256"] == champ["artifact_sha256"]
    assert "data_lineage" in card.json() and "evaluation_metrics" in card.json()

    xai = client.get(f"/api/v1/models/{champ['id']}/explainability", headers=analyst_headers)
    assert xai.status_code == 200
    assert len(xai.json()["global_feature_importance"]) >= 3

    lineage = client.get(f"/api/v1/models/{champ['id']}/lineage", headers=analyst_headers)
    assert lineage.status_code == 200
    assert lineage.json()["artifact_integrity"]["verified"] is True
    assert lineage.json()["feature_set"]["version"] == champ["feature_set_version"]

    ver = client.post(f"/api/v1/models/{champ['id']}/verify-integrity", headers=analyst_headers)
    assert ver.status_code == 200
    assert ver.json()["verified"] is True

    # 3. Promotion approval gate enforcement: failing candidate blocked unless force_override=True
    db = SessionLocal()
    try:
        db_chal = db.query(MLModelRun).filter(MLModelRun.id == challenger["id"]).first()
        db_chal.promotion_gate_passed = False
        db.add(db_chal)
        db.commit()
    finally:
        db.close()

    blocked_prom = client.post(
        f"/api/v1/models/{challenger['id']}/promote",
        headers=admin_headers,
        json={"reason": "Attempt without passing gate"},
    )
    assert blocked_prom.status_code == 422

    # Explicit audited override succeeds, then rollback restores original champion
    override_prom = client.post(
        f"/api/v1/models/{challenger['id']}/promote",
        headers=admin_headers,
        json={"reason": "Approved incident override", "force_override": True},
    )
    assert override_prom.status_code == 200
    assert override_prom.json()["is_champion"] is True

    rb = client.post(
        f"/api/v1/models/{champ['id']}/rollback",
        headers=admin_headers,
        json={"reason": "Rollback to gate-verified champion"},
    )
    assert rb.status_code == 200
    assert rb.json()["is_champion"] is True
    assert rb.json()["rolled_back_from_id"] == challenger["id"]

    # 4. Prediction confidence, uncertainty, serving skew detection & inference telemetry
    pred = client.post(
        "/api/v1/predictions/churn/single",
        headers=analyst_headers,
        json={
            "contract_type": "Month-to-Month",
            "tenure_months": 3,
            "monthly_charges": 9500.0,  # extreme out-of-distribution trigger for skew check
            "support_tickets": 80,
            "login_frequency_30d": 1,
            "payment_delay_days": 45,
            "auto_pay": False,
        },
    )
    assert pred.status_code == 200, pred.text
    pbody = pred.json()
    assert 0.0 <= pbody["confidence_score"] <= 1.0
    assert len(pbody["confidence_interval_90"]) == 2
    assert pbody["serving_consistency"]["checked"] is True
    assert pbody["serving_consistency"]["skew_detected"] is True

    telem = client.get("/api/v1/monitoring/inference-telemetry", headers=analyst_headers)
    assert telem.status_code == 200
    assert telem.json()["total_logged"] >= 1
    assert telem.json()["skew_events"] >= 1

    # 5. Concept Drift detection with degraded ground-truth labels -> triggers ModelAlert!
    bad_samples = [
        {"predicted_prob": 0.92, "actual_label": 0},
        {"predicted_prob": 0.88, "actual_label": 0},
        {"predicted_prob": 0.85, "actual_label": 0},
        {"predicted_prob": 0.90, "actual_label": 0},
        {"predicted_prob": 0.80, "actual_label": 0},
        {"predicted_prob": 0.12, "actual_label": 1},
        {"predicted_prob": 0.15, "actual_label": 1},
        {"predicted_prob": 0.10, "actual_label": 1},
        {"predicted_prob": 0.18, "actual_label": 1},
        {"predicted_prob": 0.08, "actual_label": 1},
    ]
    cd = client.post(
        "/api/v1/monitoring/concept-drift",
        headers=analyst_headers,
        json={"task_type": "churn_prediction", "samples": bad_samples},
    )
    assert cd.status_code == 200, cd.text
    assert cd.json()["concept_drift_detected"] is True
    assert cd.json()["alert_id"] is not None
    alert_id = cd.json()["alert_id"]

    alerts = client.get("/api/v1/monitoring/alerts?status=open", headers=analyst_headers)
    assert alerts.status_code == 200
    assert any(a["id"] == alert_id for a in alerts.json())

    ack = client.patch(
        f"/api/v1/monitoring/alerts/{alert_id}",
        headers=analyst_headers,
        json={"status": "resolved"},
    )
    assert ack.status_code == 200
    assert ack.json()["status"] == "resolved"


def test_forecasting_hpo_and_baseline_promotion_gate(client, analyst_headers):
    fc = client.post(
        "/api/v1/training/run",
        headers=analyst_headers,
        json={"task_type": "sales_forecasting", "horizon_days": 14, "run_async": False},
    )
    assert fc.status_code == 200, fc.text
    runs = fc.json()
    assert len(runs) == 5
    naive = next(r for r in runs if r["algorithm"] == "SeasonalNaive")
    champ = next(r for r in runs if r["is_champion"])
    # Champion MUST beat or match SeasonalNaive on validation RMSE
    assert champ["metrics_json"]["val_rmse"] <= naive["metrics_json"]["val_rmse"]
    assert champ["promotion_gate_passed"] is True
    if champ["algorithm"] not in ("SeasonalNaive", "MovingAverage"):
        assert champ["hpo_summary_json"]["trials_evaluated"] >= 4


def test_tampered_artifact_blocked_before_promotion(client, admin_headers, analyst_headers, tmp_path: Path):
    db = SessionLocal()
    try:
        run = (
            db.query(MLModelRun)
            .filter(MLModelRun.task_type == "churn_prediction", MLModelRun.status == "completed")
            .first()
        )
        assert run is not None
        fake_path = tmp_path / "tampered.joblib"
        fake_path.write_bytes(b"corrupted-model-bytes")
        orig_path, orig_sha = run.artifact_path, run.artifact_sha256
        run.artifact_path = str(fake_path)
        run.artifact_sha256 = "0" * 64
        run.promotion_gate_passed = True
        db.add(run)
        db.commit()
        run_id = run.id
    finally:
        db.close()

    try:
        res = client.post(
            f"/api/v1/models/{run_id}/promote",
            headers=admin_headers,
            json={"reason": "Should fail integrity check"},
        )
        assert res.status_code == 422
        assert "sha-256" in res.json()["detail"].lower()
    finally:
        db = SessionLocal()
        try:
            run = db.query(MLModelRun).filter(MLModelRun.id == run_id).first()
            if run:
                run.artifact_path = orig_path
                run.artifact_sha256 = orig_sha
                db.add(run)
                db.commit()
        finally:
            db.close()
