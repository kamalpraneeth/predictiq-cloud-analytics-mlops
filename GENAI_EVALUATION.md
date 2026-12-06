# PredictIQ Generative AI & RAG Evaluation Report

**Release Version:** `2.0.0`  
**Evaluation Date:** `2026-12-06`  
**Real LLM + `pgvector` CI Verification:** Run `47636782819` (`Genuine Ollama LLM + pgvector RAG Evaluation`, job `146041701282`, artifact `genai-real-llm-pgvector-eval`)  
**Live Cloud Vector Store:** Neon Free PostgreSQL 16 (`pgvector 0.8.7`, `document_chunks.embedding_vec vector(384)`)

---

## 1. Clear Separation: Genuine LLM Execution vs Cloud Safe Fallback

PredictIQ strictly enforces honest runtime labeling (`is_real_llm`, `provider`, `model`, `deployment_scope`) and **never presents deterministic fallback output as real LLM inference**:

| Deployment Environment | Vector Store | Embedding Engine | Generation Engine | `is_real_llm` | `deployment_scope` | Status |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| **CI / Local Linux & Windows with Ollama** | PostgreSQL 16 `pgvector` (`<=>` cosine operator, `vector(384)`) | Real Ollama `all-minilm` (`384-d`) | Real Ollama **`qwen2.5:0.5b`** (configurable via `OLLAMA_MODEL`, e.g. `llama3.2:1b`) | **`true`** | **`local_llm`** | **Implemented and verified in CI** (`146041701282`) |
| **Configurable Cloud LLM Provider** | PostgreSQL 16 `pgvector` | OpenAI-compatible `/embeddings` or local `384-d` semantic embedder | `OpenAICompatibleProvider` (`LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` — e.g. Groq / OpenRouter / Neon AI Gateway / vLLM) | **`true`** (when configured) | **`cloud_llm`** | **Implemented and verified locally via provider unit tests** (no paid cloud API key stored) |
| **Live Render Free (`512 MB RAM`) Production** | **Live Neon PostgreSQL 16 `pgvector 0.8.7`** (`5` chunks with live `vector(384)` embeddings) | Zero-bloat `LocalSemanticEmbedder` (`384-d` normalized semantic vector) | Grounded `deterministic_rule_based_analyst` (intentionally avoids loading a multi-GB LLM into Render's `512 MB` container) | **`false`** | **`safe_fallback`** | **Implemented and verified live** |

---

## 2. Implemented GenAI & RAG Architecture

- **Configurable Provider Abstraction (`backend/app/services/llm_provider.py`):**
  - `OllamaProvider`: calls real `/api/chat` and `/api/embed` endpoints with configurable timeout and live `/api/tags` discovery.
  - `OpenAICompatibleProvider`: calls `/chat/completions` and `/embeddings` for any OpenAI-compatible cloud or self-hosted endpoint.
  - `LocalSemanticEmbedder`: deterministic 384-dimensional hashed semantic n-gram embedding fallback requiring `< 1 MB` RAM so vector retrieval works without loading PyTorch/sentence-transformers inside the `512 MB` Render container.
- **RAG Ingestion, Chunking & Native `pgvector` Storage (`backend/app/services/rag_service.py`, `backend/app/models/rag.py`):**
  - Paragraph/sentence chunking with overlap (`chunk_document`), SHA-256 deduplication (`KnowledgeDocument.content_hash`), and PostgreSQL `pgvector` `vector(384)` synchronization (`ALTER TABLE document_chunks ADD COLUMN embedding_vec vector(384)`).
  - Tenant-isolated retrieval (`organization_id` filter enforced directly inside static parameterized `pgvector` SQL and portable cosine+lexical fallback).
- **Read-Only NL-to-SQL Engine (`backend/app/services/rag_service.py`):**
  - Converts natural-language BI questions (regional revenue, top products, churn risk, monthly trends, anomaly counts) to parameterized `SELECT` queries.
  - Protected by `validate_readonly_sql()` (blocks `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, `GRANT`, `COPY`, stacked `;` statements, SQL comments, and non-allowlisted tables like `users`/`api_keys`/`user_sessions`), `SET TRANSACTION READ ONLY`, `5s` statement timeout, and `LIMIT 50` cap.
- **Safety, Prompt Injection & Hallucination Evaluation:**
  - `detect_prompt_injection()` blocks jailbreaks (`ignore previous instructions`, `reveal system prompt`, `dump users`, `DROP TABLE`, etc.).
  - `evaluate_answer_grounding()` extracts numeric figures from the assistant's response and cross-verifies them against retrieved SQL/RAG/KPI context, computing `grounded_score` (`0.0–1.0`) and `hallucination_risk` (`low`/`medium`/`high`).
  - Persistent conversation history (`AssistantConversation`, `AssistantMessage`) with tenant-scoped `/api/v1/assistant/conversations`, `/api/v1/assistant/summarize`, and `/api/v1/assistant/forecast-explain` endpoints.

---

## 3. Executed Real LLM + `pgvector` Verification (`scripts/verify_real_llm_rag.py`)

Executed in GitHub Actions Run **`47636782819`** (`Genuine Ollama LLM + pgvector RAG Evaluation`, job `146041701282`, `2026-12-06`):
- **Environment:** `ubuntu-latest` + `pgvector/pgvector:pg16` service container + live `ollama serve` with `qwen2.5:0.5b` (chat) and `all-minilm` (embeddings).
- **Command:** `python scripts/verify_real_llm_rag.py --require-real-llm --output docs/genai_live_eval.json` (strictly fails exit code `1` if `is_real_llm != true` or if `pgvector` backend is not active!).
- **Verified Assertions (All Passed, Exit Code `0`, Artifact `genai-real-llm-pgvector-eval` `1,962` bytes):**
  1. **Real LLM Execution Confirmed:** `is_real_llm == true`, `provider == "ollama"`, `model == "qwen2.5:0.5b"`, `deployment_scope == "local_llm"`.
  2. **Native `pgvector` Vector Retrieval Confirmed:** `retrieval_backend == "pgvector_cosine"` with real Ollama `all-minilm` embeddings stored in PostgreSQL `vector(384)`.
  3. **Grounded Citations & Numerical Accuracy:** Retrieved and cited `[DOC-n:Cn]` policy/KPI chunks accurately with numerical grounding score evaluated.
  4. **Read-Only NL-to-SQL Execution:** Generated and executed read-only SQL against `fact_sales`/`dim_region` cleanly; blocked destructive SQL (`DROP TABLE`, `SELECT * FROM users`).
  5. **Tenant-Isolated Retrieval:** Org A private policy document retrieved for Org A queries and strictly absent (`0` leaked chunks) from Org B queries.
  6. **Prompt Injection & Unsupported Question Boundaries:** Prompt injection attempts blocked cleanly; out-of-domain questions (e.g., Tokyo weather) rejected without hallucinated answers.
  7. **Automated Summaries & Forecast Explanations:** Both `/assistant/summarize` and `/assistant/forecast-explain` verified with real LLM synthesis + numerical grounding.

---

## 4. Live Render Production + Neon `pgvector` Verification (`2026-12-06`)

Verified live via `Neon:run_sql` on production branch `br-gentle-base-bdiq7gcg`, HTTPS probes, and Playwright E2E (`deployed_11_ai_assistant.png`):
- `GET /api/v1/assistant/status` -> `vector_store: "postgresql_pgvector"`, `indexed_documents: 2`, `active_deployment_scope: "safe_fallback"`, `is_real_llm_available: false`.
- `Neon:run_sql` confirmed **`5 / 5`** `document_chunks` populated with live non-null `vector(384)` values (`pgvector 0.8.7`).
- Live Playwright UI verified `"Which region generates the highest revenue?"` returning **`GROUNDING: 100% (LOW RISK)`**, inline citation `[DOC-1:C0]`, clickable citation pills, unsupported-domain rejection (`Tokyo weather`), and SQL/prompt injection blocking (`DROP TABLE fact_sales; SELECT * FROM users`).
- Local Pytest suite `tests/test_genai_rag.py` (`3/3`) and `tests/test_assistant_reports_cloud.py` (`6/6`) passed 100%.
