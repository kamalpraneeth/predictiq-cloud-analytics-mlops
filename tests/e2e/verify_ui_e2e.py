"""End-to-end Playwright browser verification and real screenshot capture for PredictIQ."""

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE_URL = "http://localhost:5173"
ROOT = Path(__file__).resolve().parents[2]
SCREENSHOT_DIR = ROOT / "docs" / "screenshots"


def wait_settled(page, timeout_ms: int = 12000) -> None:
    page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
    try:
        page.locator(".animate-spin").first.wait_for(state="hidden", timeout=10000)
    except Exception:
        pass
    page.wait_for_timeout(850)


def main() -> int:
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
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

        # 1. Login page & Demo Login
        page.goto(f"{BASE_URL}/login", wait_until="domcontentloaded")
        page.get_by_role("button", name="Admin Demo").wait_for(state="visible", timeout=15000)
        page.screenshot(path=str(SCREENSHOT_DIR / "01_login.png"), full_page=True)

        page.get_by_role("button", name="Admin Demo").click()
        page.wait_for_url(f"{BASE_URL}/", timeout=15000)
        page.get_by_text("Total Revenue", exact=False).first.wait_for(state="visible", timeout=15000)
        wait_settled(page)
        page.screenshot(path=str(SCREENSHOT_DIR / "02_executive_overview.png"), full_page=True)

        # Verify dynamic Region filter updates KPIs
        rev_all = page.locator("p[title^='$']").first.inner_text()
        page.locator("#ex-reg").select_option("North America")
        wait_settled(page)
        rev_na = page.locator("p[title^='$']").first.inner_text()
        assert rev_all != rev_na, f"Expected Region filter to update revenue ({rev_all} vs {rev_na})"
        page.get_by_role("button", name="Reset").click()
        wait_settled(page)
        visited_routes.append({"route": "/", "filtered_rev_na": rev_na, "ok": True})

        # 2. Navigate across every SPA module route via sidebar links
        routes = [
            ("/datasets", "03_data_management.png", "Upload File"),
            ("/etl", None, "ETL"),
            ("/analytics/sales", "04_sales_analytics.png", "Sales Analytics"),
            ("/analytics/customers", None, "Customer Analytics"),
            ("/churn", "05_churn_prediction.png", "Churn Prediction"),
            ("/forecasting", "06_sales_forecasting.png", "Sales Forecasting"),
            ("/segmentation", "07_segmentation.png", "Segmentation"),
            ("/anomalies", "08_anomaly_detection.png", "Anomaly Detection"),
            ("/training", None, "Training & MLflow"),
            ("/registry", "09_model_registry.png", "Model Registry"),
            ("/monitoring", "10_model_monitoring.png", "Model Monitoring"),
            ("/reports", "12_reports_powerbi.png", "Microsoft Power BI"),
            ("/system-health", None, "System Health"),
            ("/settings", None, "Settings"),
        ]

        for route, shot, expected_text in routes:
            page.locator(f"aside nav a[href='{route}']").first.click()
            wait_settled(page)
            page.get_by_text(expected_text, exact=False).first.wait_for(state="visible", timeout=15000)
            body_len = len(page.locator("#root").inner_text().strip())
            assert body_len > 80, f"Sparse render on {route}"
            if shot:
                page.screenshot(path=str(SCREENSHOT_DIR / shot), full_page=True)
            visited_routes.append({"route": route, "chars": body_len, "ok": True})

        # 2b. Interactive Churn Single-Customer Form & SHAP Drivers check
        page.locator("aside nav a[href='/churn']").first.click()
        wait_settled(page)
        page.get_by_role("button", name="Predict Risk").click()
        page.get_by_text("Probability (", exact=False).wait_for(state="visible", timeout=15000)
        wait_settled(page)
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(150)
        page.screenshot(path=str(SCREENSHOT_DIR / "05_churn_prediction.png"), full_page=True)

        # 2c. Interactive Reports & Power BI Export downloads check
        page.locator("aside nav a[href='/reports']").first.click()
        wait_settled(page)
        with page.expect_download(timeout=20000) as dl_zip:
            page.get_by_role("button", name="Download Power BI CSV Bundle (.zip)").click()
        assert dl_zip.value.suggested_filename == "predictiq_powerbi_star_schema_csv.zip"
        with page.expect_download(timeout=20000) as dl_xlsx:
            page.get_by_role("button", name="Download Star Schema Excel (.xlsx)").click()
        assert dl_xlsx.value.suggested_filename == "predictiq_powerbi_star_schema.xlsx"
        with page.expect_download(timeout=20000) as dl_pdf:
            page.get_by_role("button", name="pdf", exact=True).first.click()
        assert dl_pdf.value.suggested_filename == "predictiq_executive_summary.pdf"

        # 3. AI Business Assistant interactive check (factual + unsupported + injection guard)
        page.locator("aside nav a[href='/assistant']").first.click()
        wait_settled(page)
        suggested_btn = page.get_by_role("button", name="Which region generates the highest revenue?")
        suggested_btn.wait_for(state="visible", timeout=15000)
        suggested_btn.click()
        page.get_by_text("deterministic_rule_based_analyst", exact=False).wait_for(
            state="visible", timeout=15000
        )
        wait_settled(page)
        page.screenshot(path=str(SCREENSHOT_DIR / "11_ai_assistant.png"), full_page=True)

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

        # 4. Theme Toggle check (light <-> dark) & Light Executive screenshot
        page.locator("aside nav a[href='/']").first.click()
        wait_settled(page)
        theme_btn = page.locator("button[aria-label^='Switch to ']").first
        theme_btn.wait_for(state="visible", timeout=10000)
        before_dark = page.evaluate("document.documentElement.classList.contains('dark')")
        theme_btn.click()
        page.wait_for_timeout(450)
        after_dark = page.evaluate("document.documentElement.classList.contains('dark')")
        assert before_dark != after_dark, "Theme toggle did not flip html.dark class"
        page.screenshot(path=str(SCREENSHOT_DIR / "13_executive_toggled_theme.png"), full_page=True)
        theme_btn.click()
        browser.close()

    report = {
        "routes_verified": len(visited_routes),
        "interactive_checks": [
            "region_filter_and_reset",
            "churn_single_predict_with_shap",
            "reports_zip_xlsx_pdf_downloads",
            "assistant_factual_unsupported_and_injection_guards",
            "dark_light_theme_toggle",
        ],
        "screenshots_captured": len(list(SCREENSHOT_DIR.glob("*.png"))),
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
