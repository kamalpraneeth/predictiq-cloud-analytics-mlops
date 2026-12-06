"""Phase 12 Genuine GenAI, Tenant-Aware RAG, NL2SQL Firewall, Hallucination Eval & Conversation Tests."""

from app.services.rag_service import (
    chunk_document_text,
    evaluate_answer_grounding,
    validate_readonly_sql,
)


def test_rag_chunking_tenant_isolation_semantic_search_and_citations(client):
    # Register two separate tenant organizations
    org_a = client.post(
        "/api/v1/auth/register",
        json={
            "email": "rag.a@alpha-ai.example",
            "full_name": "Alpha Analyst",
            "password": "RagPassword#2026!",
            "organization_name": "Alpha AI Corp",
        },
    )
    assert org_a.status_code == 201
    hdr_a = {"Authorization": f"Bearer {org_a.json()['access_token']}"}

    org_b = client.post(
        "/api/v1/auth/register",
        json={
            "email": "rag.b@beta-ai.example",
            "full_name": "Beta Analyst",
            "password": "RagPassword#2026!",
            "organization_name": "Beta AI Corp",
        },
    )
    assert org_b.status_code == 201
    hdr_b = {"Authorization": f"Bearer {org_b.json()['access_token']}"}

    # Org A ingests a confidential strategic memo with distinct metrics
    ingest = client.post(
        "/api/v1/assistant/documents",
        headers=hdr_a,
        json={
            "title": "Alpha Zephyr Renewal Strategy",
            "content": (
                "Project Zephyr targets a 42.5% reduction in Month-to-Month churn across EMEA accounts.\n\n"
                "The approved retention budget for Zephyr is $185,000 in Q4 with a mandatory 24-hour executive escalation SLA "
                "whenever account health index drops below 12."
            ),
            "source_type": "upload",
        },
    )
    assert ingest.status_code == 201, ingest.text
    doc_id = ingest.json()["id"]
    assert ingest.json()["chunk_count"] >= 1

    # Org A semantic search retrieves Project Zephyr cleanly
    search_a = client.post(
        "/api/v1/assistant/search",
        headers=hdr_a,
        json={"query": "What is the Project Zephyr retention budget and SLA?", "top_k": 3},
    )
    assert search_a.status_code == 200
    assert any("Zephyr" in r["document_title"] for r in search_a.json()["results"])

    # Org B MUST NOT retrieve Org A's private RAG document!
    search_b = client.post(
        "/api/v1/assistant/search",
        headers=hdr_b,
        json={"query": "Project Zephyr retention budget $185,000", "top_k": 5},
    )
    assert search_b.status_code == 200
    assert all("Zephyr" not in r["document_title"] for r in search_b.json()["results"])
    assert all("185,000" not in r["content"] for r in search_b.json()["results"])

    # Public demo viewer MUST NOT see Org A's private document either
    demo = client.post("/api/v1/auth/demo")
    demo_hdr = {"Authorization": f"Bearer {demo.json()['access_token']}"}
    demo_docs = client.get("/api/v1/assistant/documents", headers=demo_hdr)
    assert demo_docs.status_code == 200
    assert all(d["id"] != doc_id for d in demo_docs.json())

    # Org B cannot delete Org A's document
    assert client.delete(f"/api/v1/assistant/documents/{doc_id}", headers=hdr_b).status_code == 403

    # Multi-turn conversation history + citations + hallucination grounding
    q1 = client.post(
        "/api/v1/assistant/query",
        headers=hdr_a,
        json={"question": "What is the Project Zephyr retention budget?", "use_ollama": False},
    )
    assert q1.status_code == 200, q1.text
    body1 = q1.json()
    assert "$185,000" in body1["answer"] or "Zephyr" in body1["answer"]
    assert body1["is_real_llm"] is False
    assert body1["deployment_scope"] == "safe_fallback"
    assert body1["conversation_id"]
    assert len(body1["citations"]) >= 1
    assert body1["hallucination_eval"]["hallucination_risk"] == "low"

    convs = client.get("/api/v1/assistant/conversations", headers=hdr_a)
    assert convs.status_code == 200
    assert any(c["conversation_id"] == body1["conversation_id"] for c in convs.json())

    hist = client.get(f"/api/v1/assistant/conversations/{body1['conversation_id']}", headers=hdr_a)
    assert hist.status_code == 200
    assert len(hist.json()["messages"]) == 2


def test_nl2sql_readonly_execution_and_injection_firewall(client, analyst_headers):
    # Ensure star schema has data
    client.post(
        "/api/v1/datasets/synthetic",
        headers=analyst_headers,
        json={"dataset_type": "retail_transactions", "seed": 42, "run_etl": True},
    )

    # Valid NL2SQL read-only query
    ok = client.post(
        "/api/v1/assistant/nl2sql",
        headers=analyst_headers,
        json={"question": "Which region generates the highest revenue?"},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["read_only_enforced"] is True
    assert ok.json()["row_count"] >= 1

    # Dangerous SQL attempts rejected by SQL firewall (422)
    for bad_sql in (
        "DELETE FROM fact_sales",
        "SELECT * FROM users",
        "SELECT * FROM fact_sales; DROP TABLE fact_sales",
        "SELECT * FROM api_keys",
        "PRAGMA table_info(users)",
    ):
        res = client.post(
            "/api/v1/assistant/nl2sql",
            headers=analyst_headers,
            json={"question": "test query", "custom_sql": bad_sql},
        )
        assert res.status_code == 422, f"Expected 422 for {bad_sql}, got {res.status_code}"

    # Verify validate_readonly_sql injects LIMIT cap
    capped = validate_readonly_sql("SELECT region_name FROM dim_region")
    assert "LIMIT 50" in capped

    # Executive automated summary endpoint
    summ = client.post("/api/v1/assistant/summarize?use_ollama=false", headers=analyst_headers)
    assert summ.status_code == 200
    assert "Revenue" in summ.json()["answer"]


def test_hallucination_evaluator_and_mocked_real_llm_provider(client, analyst_headers, monkeypatch):
    from app.services import assistant_service

    # 1. Grounding evaluator flags fabricated numbers accurately
    eval_good = evaluate_answer_grounding(
        "North America revenue is $3,200,500.00 [DOC-1:C0].",
        [{"content": "North America generated $3,200,500.00 total revenue."}],
        None,
        {},
    )
    assert eval_good["hallucination_risk"] == "low"
    assert eval_good["inline_citations_count"] == 1

    eval_bad = evaluate_answer_grounding(
        "Revenue hit $99,888,777.00 with 78,432 orders and $44,123,000 profit.",
        [{"content": "Total revenue was $8,408,516.00 across 4,364 orders."}],
        None,
        {},
    )
    assert eval_bad["hallucination_risk"] == "high"
    assert len(eval_bad["unverified_numbers"]) >= 2

    # 2. Verify provider abstraction properly distinguishes genuine LLM execution from fallback
    class _StubRealProvider:
        def chat(self, messages, temperature=0.1, max_tokens=450):
            return {
                "content": "Grounded LLM analysis: North America leads regional revenue [DOC-1:C0].",
                "provider": "ollama",
                "model": "qwen2.5:0.5b",
                "deployment_scope": "local_llm",
                "is_real_llm": True,
                "latency_ms": 42.0,
            }

    monkeypatch.setattr(
        assistant_service,
        "_select_active_llm",
        lambda db, use_ollama: (_StubRealProvider(), {"available": True, "model": "qwen2.5:0.5b"}),
    )
    llm_res = client.post(
        "/api/v1/assistant/query",
        headers=analyst_headers,
        json={"question": "Which region generates the highest revenue?", "use_ollama": True},
    )
    assert llm_res.status_code == 200
    body = llm_res.json()
    assert body["is_real_llm"] is True
    assert body["provider"] == "ollama"
    assert body["model"] == "qwen2.5:0.5b"
    assert body["deployment_scope"] == "local_llm"
    assert body["engine"] == "ollama:qwen2.5:0.5b"

    # Chunking helper sanity
    chunks = chunk_document_text("Paragraph one. " * 40 + "\n\n" + "Paragraph two. " * 40, chunk_size=250, overlap=40)
    assert len(chunks) >= 3


def test_cloud_openai_compatible_provider_and_429_quota_fallback(client, analyst_headers, monkeypatch):
    from app.services import assistant_service
    from app.services.llm_provider import LLMQuotaExceededError, OpenAICompatibleProvider

    # 1. Verify OpenAICompatibleProvider live-compatible response labeling
    cloud_provider = OpenAICompatibleProvider(
        base_url="https://api.groq.com/openai/v1",
        api_key="gsk_test_dummy_key",
        model="llama-3.3-70b-versatile",
    )
    assert cloud_provider.is_configured is True
    assert cloud_provider.health_check()["deployment_scope"] == "cloud_llm"

    class _QuotaExhaustedProvider:
        def chat(self, messages, temperature=0.1, max_tokens=450):
            raise LLMQuotaExceededError("HTTP 429 rate limit exceeded")

    monkeypatch.setattr(
        assistant_service,
        "_select_active_llm",
        lambda db, use_ollama: (_QuotaExhaustedProvider(), {"available": False}),
    )
    res = client.post(
        "/api/v1/assistant/query",
        headers=analyst_headers,
        json={"question": "Which region generates the highest revenue?", "use_ollama": True},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["is_real_llm"] is False
    assert body["deployment_scope"] == "safe_fallback"
    assert "fallback:provider_quota_exhausted" in body["tools_used"]
    assert "North America" in body["answer"] or "Revenue" in body["answer"]


def test_deprecated_model_autodiscovery_timeout_http_fallback_redaction_and_demo_ratelimit(
    client, analyst_headers, monkeypatch
):
    import httpx

    from app.core.rate_limiter import inference_rate_limiter
    from app.services import assistant_service, llm_provider
    from app.services.llm_provider import (
        LLMProviderHTTPError,
        LLMTimeoutError,
        OpenAICompatibleProvider,
    )

    # 1. Verify deprecated 404 model_not_found auto-discovers live /models chat model and strips <think> tags
    llm_provider._CLOUD_MODEL_CACHE.clear()
    calls = []

    class _FakeResp:
        def __init__(self, status_code, payload=None, text=""):
            self.status_code = status_code
            self._payload = payload or {}
            self.text = text or str(payload or "")
            self.reason_phrase = "ERR" if status_code >= 400 else "OK"

        def json(self):
            return self._payload

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, headers=None):
            calls.append(("GET", url))
            return _FakeResp(
                200,
                {
                    "data": [
                        {"id": "whisper-large-v3", "active": True},
                        {"id": "openai/gpt-oss-120b", "active": True},
                        {"id": "qwen/qwen3-32b", "active": True},
                    ]
                },
            )

        def post(self, url, headers=None, json=None):
            calls.append(("POST", (json or {}).get("model")))
            if (json or {}).get("model") == "llama-3.3-70b-versatile":
                return _FakeResp(404, {"error": {"code": "model_not_found", "message": "decommissioned"}})
            return _FakeResp(
                200,
                {
                    "model": "openai/gpt-oss-120b",
                    "choices": [
                        {
                            "message": {
                                "content": "<think>Verify KPI</think>North America leads revenue at $3,568,169.00 [DOC-1:C0]."
                            }
                        }
                    ],
                    "usage": {"prompt_tokens": 210, "completion_tokens": 28, "total_tokens": 238},
                },
            )

    monkeypatch.setattr(httpx, "Client", _FakeClient)
    provider = OpenAICompatibleProvider(
        base_url="https://api.groq.com/openai/v1",
        api_key="  gsk_fake_key_with_whitespace_12345  ",
        model="llama-3.3-70b-versatile",
    )
    assert provider.api_key == "gsk_fake_key_with_whitespace_12345"
    out = provider.chat([{"role": "user", "content": "Which region leads?"}])
    assert out["is_real_llm"] is True
    assert out["model"] == "openai/gpt-oss-120b"
    assert "<think>" not in out["content"]
    assert "North America" in out["content"]
    assert out["usage"]["total_tokens"] == 238

    # 2. Verify outbound cloud LLM sanitization strips PII/secrets before transmission
    raw_sensitive = (
        "Contact admin@corp.example with gsk_1234567890abcdefghij and "
        "postgresql://predictiq_app:npg_SecretPass99@host/db"
    )
    redacted = assistant_service._sanitize_outbound_llm_text(raw_sensitive)
    assert "admin@corp.example" not in redacted
    assert "gsk_1234567890" not in redacted
    assert "npg_SecretPass99" not in redacted
    assert "[REDACTED_EMAIL]" in redacted
    assert "[REDACTED_API_KEY]" in redacted

    # 3. Verify graceful fallback on timeout and HTTP 503 API error
    class _TimeoutProvider:
        def chat(self, messages, temperature=0.1, max_tokens=450):
            raise LLMTimeoutError("upstream timed out")

    class _Http503Provider:
        def chat(self, messages, temperature=0.1, max_tokens=450):
            raise LLMProviderHTTPError(503, "service unavailable")

    inference_rate_limiter.reset()
    monkeypatch.setattr(
        assistant_service,
        "_select_active_llm",
        lambda db, use_ollama: (_TimeoutProvider(), {"available": False}),
    )
    t_res = client.post(
        "/api/v1/assistant/query",
        headers=analyst_headers,
        json={"question": "Which region generates the highest revenue?", "use_ollama": True},
    )
    assert t_res.status_code == 200
    assert t_res.json()["is_real_llm"] is False
    assert "fallback:provider_timeout" in t_res.json()["tools_used"]

    monkeypatch.setattr(
        assistant_service,
        "_select_active_llm",
        lambda db, use_ollama: (_Http503Provider(), {"available": False}),
    )
    e_res = client.post(
        "/api/v1/assistant/query",
        headers=analyst_headers,
        json={"question": "Which region generates the highest revenue?", "use_ollama": True},
    )
    assert e_res.status_code == 200
    assert e_res.json()["is_real_llm"] is False
    assert "fallback:provider_http_503" in e_res.json()["tools_used"]

    # 4. Verify strict public demo rate limiting protects Groq free-tier quota (HTTP 429)
    inference_rate_limiter.reset()
    demo_tok = client.post("/api/v1/auth/demo").json()["access_token"]
    demo_hdr = {"Authorization": f"Bearer {demo_tok}", "X-Forwarded-For": "203.0.113.55"}
    monkeypatch.setattr(
        assistant_service,
        "_select_active_llm",
        lambda db, use_ollama: (None, {"available": False}),
    )
    statuses = []
    for _ in range(9):
        r = client.post(
            "/api/v1/assistant/query",
            headers=demo_hdr,
            json={"question": "What is total revenue?", "use_ollama": False},
        )
        statuses.append(r.status_code)
    assert statuses[:8] == [200] * 8
    assert statuses[8] == 429
    inference_rate_limiter.reset()
