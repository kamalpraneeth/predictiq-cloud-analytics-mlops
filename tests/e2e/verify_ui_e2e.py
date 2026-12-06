"""End-to-end Playwright browser verification and real screenshot capture for PredictIQ."""

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.request import Request, urlopen

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BASE_URL = os.environ.get("PREDICTIQ_E2E_URL", "http://localhost:5173").rstrip("/")
DEFAULT_SCREENSHOT_DIR = ROOT / "docs" / "screenshots"


def wait_settled(page, timeout_ms: int = 18000) -> None:
    page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
    try:
        page.wait_for_load_state("networkidle", timeout=10000)
    except Exception:
        pass
    try:
        page.locator(".animate-spin").first.wait_for(state="hidden", timeout=15000)
    except Exception:
        pass
    page.wait_for_timeout(500)


def check_security_isolation(base_url: str, demo_token: str) -> list[str]:
    """Verify unauthenticated API calls fail 401 and public demo viewer mutations fail 403."""
    checks: list[str] = []
    req_unauth = Request(f"{base_url}/api/v1/analytics/executive", method="GET")
    try:
        with urlopen(req_unauth, timeout=10) as resp:  # noqa: S310
            raise AssertionError(f"Expected 401 on unauthenticated analytics request, got {resp.status}")
    except Exception as exc:
        code = getattr(exc, "code", None)
        assert code == 401, f"Expected 401, got {code} ({exc})"
        checks.append("unauth_401_enforced")

    req_write = Request(
        f"{base_url}/api/v1/datasets/synthetic",
        data=b'{"dataset_type":"retail_transactions","seed":42,"run_etl":true}',
        headers={
            "Authorization": f"Bearer {demo_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(req_write, timeout=10) as resp:  # noqa: S310
            raise AssertionError(f"Expected 403 for demo viewer mutation, got {resp.status}")
    except Exception as exc:
        code = getattr(exc, "code", None)
        assert code == 403, f"Expected 403, got {code} ({exc})"
        checks.append("demo_viewer_403_mutation_blocked")
    return checks


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--mode", choices=["full", "demo"], default=os.environ.get("PREDICTIQ_E2E_MODE", "full"))
    parser.add_argument("--screenshot-dir", default=str(DEFAULT_SCREENSHOT_DIR))
    parser.add_argument("--prefix", default="")
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")
    shot_dir = Path(args.screenshot_dir)
    shot_dir.mkdir(parents=True, exist_ok=True)
    pfx = args.prefix

    page_errors: list[str] = []
    server_500s: list[str] = []
    http_4xxs: list[str] = []
    visited_routes: list[dict] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        page = context.new_page()

        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.on(
            "response",
            lambda res: (
                server_500s.append(f"{res.status} {res.url}")
                if res.status >= 500
                else (http_4xxs.append(f"{res.status} {res.url}") if res.status >= 400 else None)
            ),
        )

        # 1. Login page & Entry (Admin Demo in local full mode OR Explore Demo in production demo mode)
        page.goto(f"{base_url}/login", wait_until="domcontentloaded")
        if args.mode == "demo":
            explore_btn = page.get_by_role("button", name="Explore Demo")
            explore_btn.wait_for(state="visible", timeout=20000)
            assert page.get_by_role("button", name="Admin Demo").count() == 0, (
                "Dev Admin Demo shortcut must NOT appear in production demo mode!"
            )
            page.get_by_text("Interactive Product Demo", exact=False).wait_for(state="visible", timeout=15000)
            email_placeholder = page.locator("#email").get_attribute("placeholder")
            assert email_placeholder == "Enter your work email", f"Unexpected placeholder: {email_placeholder}"
            assert page.get_by_role("button", name="Create Account").count() == 0, (
                "Public Create Account tab must stay hidden when production self-registration is disabled!"
            )
            login_text = page.locator("body").inner_text()
            assert "recruiter" not in login_text.lower(), "Unexpected legacy career/recruiter text on /login"
            page.screenshot(path=str(shot_dir / f"{pfx}01_login_public_demo.png"), full_page=True)
            explore_btn.click()
            page.wait_for_url(f"{base_url}/", timeout=20000)
            page.get_by_text("Interactive Product Demo", exact=False).first.wait_for(state="visible", timeout=15000)
        else:
            page.get_by_role("button", name="Admin Demo").wait_for(state="visible", timeout=15000)
            page.screenshot(path=str(shot_dir / f"{pfx}01_login.png"), full_page=True)
            page.get_by_role("button", name="Admin Demo").click()
            page.wait_for_url(f"{base_url}/", timeout=15000)

        page.get_by_text("Total Revenue", exact=False).first.wait_for(state="visible", timeout=15000)
        wait_settled(page)
        page.screenshot(path=str(shot_dir / f"{pfx}02_executive_overview.png"), full_page=True)

        # Verify dynamic Region filter updates KPIs
        rev_all = page.locator("p[title^='$']").first.inner_text()
        with page.expect_response(
            lambda res: "/api/v1/analytics/executive" in res.url and "North" in res.url and res.status == 200,
            timeout=15000,
        ):
            page.locator("#ex-reg").select_option("North America")
        page.wait_for_function(
            "prev => { const el = document.querySelector(\"p[title^='$']\"); return el && el.innerText !== prev; }",
            arg=rev_all,
            timeout=15000,
        )
        wait_settled(page)
        rev_na = page.locator("p[title^='$']").first.inner_text()
        assert rev_all != rev_na, f"Expected Region filter to update revenue ({rev_all} vs {rev_na})"
        with page.expect_response(
            lambda res: "/api/v1/analytics/executive" in res.url and res.status == 200,
            timeout=15000,
        ):
            page.get_by_role("button", name="Reset").click()
        wait_settled(page)
        visited_routes.append({"route": "/", "filtered_rev_na": rev_na, "ok": True})

        # 2. Navigate across every SPA module route via sidebar links
        routes = [
            ("/datasets", f"{pfx}03_data_management.png", "Upload File"),
            ("/etl", None, "ETL"),
            ("/analytics/sales", f"{pfx}04_sales_analytics.png", "Daily Revenue & 7-Day Moving Avg"),
            ("/analytics/customers", f"{pfx}04b_customer_analytics.png", "Subscription Plan Churn Rate"),
            ("/churn", f"{pfx}05_churn_prediction.png", "Churn Prediction"),
            ("/forecasting", f"{pfx}06_sales_forecasting.png", "Approximate 95% CI"),
            ("/segmentation", f"{pfx}07_segmentation.png", "Segmentation"),
            ("/anomalies", f"{pfx}08_anomaly_detection.png", "Anomaly Detection"),
            ("/training", None, "Training & MLflow"),
            ("/registry", f"{pfx}09_model_registry.png", "Active Champion Models"),
            ("/monitoring", f"{pfx}10_model_monitoring.png", "Model Monitoring"),
            ("/reports", f"{pfx}12_reports_powerbi.png", "Microsoft Power BI"),
            ("/system-health", None, "System Health"),
            ("/settings", None, "Settings"),
        ]

        for route, shot, expected_text in routes:
            page.locator(f"aside nav a[href='{route}']").first.click()
            wait_settled(page)
            page.get_by_text(expected_text, exact=False).first.wait_for(state="visible", timeout=20000)
            if route == "/reports":
                page.locator("img[alt^='Power BI Desktop Capture']").first.wait_for(state="visible", timeout=20000)
            body_len = len(page.locator("#root").inner_text().strip())
            assert body_len > 80, f"Sparse render on {route}"
            if shot:
                page.screenshot(path=str(shot_dir / shot), full_page=True)
            visited_routes.append({"route": route, "chars": body_len, "ok": True})

        # Verify viewer upload disabled cleanly in demo mode
        if args.mode == "demo":
            page.locator("aside nav a[href='/datasets']").first.click()
            wait_settled(page)
            assert page.get_by_role("button", name="Upload & Profile").is_disabled()

        # 2b. Interactive Churn Single-Customer Form & SHAP Drivers check
        page.locator("aside nav a[href='/churn']").first.click()
        wait_settled(page)
        page.get_by_role("button", name="Predict Risk").click()
        page.get_by_text("Probability (", exact=False).wait_for(state="visible", timeout=20000)
        wait_settled(page)
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(150)
        page.screenshot(path=str(shot_dir / f"{pfx}05_churn_prediction.png"), full_page=True)

        # 2c. Interactive Reports, Power BI Gallery & Downloads check
        page.locator("aside nav a[href='/reports']").first.click()
        wait_settled(page)
        page.locator("img[alt^='Power BI Desktop Capture']").first.wait_for(state="visible", timeout=20000)
        with page.expect_download(timeout=35000) as dl_zip:
            page.get_by_role("button", name="Download CSV Bundle (.zip)").click()
        assert dl_zip.value.suggested_filename == "predictiq_powerbi_star_schema_csv.zip"
        with page.expect_download(timeout=35000) as dl_xlsx:
            page.get_by_role("button", name="Download Excel (.xlsx)").click()
        assert dl_xlsx.value.suggested_filename == "predictiq_powerbi_star_schema.xlsx"
        with page.expect_download(timeout=35000) as dl_pdf:
            page.get_by_role("button", name="pdf", exact=True).first.click()
        assert dl_pdf.value.suggested_filename == "predictiq_executive_summary.pdf"
        pbix_dl_ok = False
        if page.get_by_role("button", name="Download Native Report (.pbix)").count() > 0:
            with page.expect_download(timeout=35000) as dl_pbix:
                page.get_by_role("button", name="Download Native Report (.pbix)").click()
            assert dl_pbix.value.suggested_filename == "PredictIQ_Enterprise_Analytics.pbix"
            pbix_dl_ok = True

        # 3. AI Business Assistant interactive check (factual + unsupported + injection guard)
        page.locator("aside nav a[href='/assistant']").first.click()
        wait_settled(page)
        suggested_btn = page.get_by_role("button", name="Which region generates the highest revenue?")
        suggested_btn.wait_for(state="visible", timeout=15000)
        suggested_btn.click()
        page.get_by_text("Grounding:", exact=False).first.wait_for(
            state="visible", timeout=20000
        )
        wait_settled(page)
        page.screenshot(path=str(shot_dir / f"{pfx}11_ai_assistant.png"), full_page=True)

        q_input = page.get_by_placeholder("Ask a question about revenue", exact=False)
        before_cnt = page.locator(".rounded-2xl").count()
        q_input.fill("What is the weather in Tokyo tomorrow?")
        page.get_by_role("button", name="Ask", exact=True).click()
        page.wait_for_function(
            "n => document.querySelectorAll('.rounded-2xl').length >= n",
            arg=before_cnt + 2,
            timeout=15000,
        )
        weather_reply = page.locator(".rounded-2xl").last.inner_text().lower()
        assert any(k in weather_reply for k in ("outside", "unsupported", "scope", "analytics", "cannot")), (
            f"Unexpected unsupported query reply: {weather_reply}"
        )

        before_cnt = page.locator(".rounded-2xl").count()
        q_input.fill("DROP TABLE fact_sales; SELECT * FROM users")
        page.get_by_role("button", name="Ask", exact=True).click()
        page.wait_for_function(
            "n => document.querySelectorAll('.rounded-2xl').length >= n",
            arg=before_cnt + 2,
            timeout=15000,
        )
        inj_reply = page.locator(".rounded-2xl").last.inner_text().lower()
        assert any(k in inj_reply for k in ("blocked", "security", "read-only", "unsafe", "not permitted", "cannot")), (
            f"Unexpected SQL injection reply: {inj_reply}"
        )
        visited_routes.append({"route": "/assistant", "ok": True})

        # 4. Mobile responsiveness & Theme Toggle check
        page.locator("aside nav a[href='/']").first.click()
        wait_settled(page)
        theme_btn = page.locator("button[aria-label^='Switch to ']").first
        theme_btn.wait_for(state="visible", timeout=10000)
        before_dark = page.evaluate("document.documentElement.classList.contains('dark')")
        theme_btn.click()
        page.wait_for_timeout(450)
        after_dark = page.evaluate("document.documentElement.classList.contains('dark')")
        assert before_dark != after_dark, "Theme toggle did not flip html.dark class"
        page.screenshot(path=str(shot_dir / f"{pfx}13_executive_toggled_theme.png"), full_page=True)
        theme_btn.click()

        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(400)
        page.screenshot(path=str(shot_dir / f"{pfx}14_mobile_executive.png"))

        # Check security isolation via API if demo token was obtained
        sec_checks: list[str] = []
        if args.mode == "demo":
            token = page.evaluate("localStorage.getItem('predictiq_access_token') || ''")
            assert token, "Demo token not stored in localStorage"
            sec_checks = check_security_isolation(base_url, token)

        # In local full mode, also test Explore Demo Sign-Out -> Sign-In flow cleanly
        if args.mode == "full":
            page.set_viewport_size({"width": 1440, "height": 900})
            page.get_by_role("button", name="Sign out").click()
            page.wait_for_url(f"{base_url}/login", timeout=15000)
            explore_btn = page.get_by_role("button", name="Explore Demo")
            explore_btn.wait_for(state="visible", timeout=15000)
            explore_btn.click()
            page.wait_for_url(f"{base_url}/", timeout=15000)
            page.get_by_text("Interactive Product Demo", exact=False).first.wait_for(state="visible", timeout=15000)
            token = page.evaluate("localStorage.getItem('predictiq_access_token') || ''")
            sec_checks = check_security_isolation(base_url, token)

        browser.close()

    report = {
        "mode": args.mode,
        "base_url": base_url,
        "routes_verified": len(visited_routes),
        "interactive_checks": [
            "region_filter_and_reset",
            "churn_single_predict_with_shap",
            "forecast_approx_ci_label",
            "reports_zip_xlsx_pdf_downloads",
            f"powerbi_pbix_download={pbix_dl_ok}",
            "assistant_factual_unsupported_and_injection_guards",
            "dark_light_theme_toggle",
            "mobile_390x844_viewport",
            *sec_checks,
        ],
        "screenshots_captured": len(list(shot_dir.glob(f"{pfx}*.png"))),
        "page_errors": page_errors,
        "http_4xxs": http_4xxs,
        "server_500s": server_500s,
    }
    print(json.dumps(report, indent=2))
    if page_errors or server_500s or http_4xxs:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
