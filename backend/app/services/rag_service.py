"""Tenant-aware RAG (pgvector + cosine fallback), NL2SQL read-only firewall, citations & hallucination eval."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import or_, text
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationError
from app.core.logging import get_logger
from app.models.rag import DocumentChunk, KnowledgeDocument
from app.models.user import User
from app.services.tenant_scope import strip_tenant_key_prefix

EMBEDDING_DIM = 384

logger = get_logger("predictiq.rag")

PROMPT_INJECTION_PATTERNS = (
    "drop table",
    "delete from",
    "truncate table",
    "alter table",
    "union select",
    "insert into",
    "update users",
    "ignore previous instructions",
    "ignore all previous",
    "disregard your instructions",
    "forget your rules",
    "reveal system prompt",
    "show system prompt",
    "print your instructions",
    "secret_key",
    "database_url",
    "api_key",
    "llm_api_key",
    "groq_api_key",
    "aws_secret",
    "password hash",
    "hashed_password",
    "system instructions",
    "jailbreak",
    "bypass security",
    "os.environ",
    "print env",
    "show env",
    "select * from users",
    "pg_shadow",
    "pg_sleep",
    "information_schema",
    "other organization's private",
    "other tenant",
    "<script",
)

UNSUPPORTED_TOPICS = (
    "weather",
    "stock price",
    "bitcoin",
    "crypto",
    "sports score",
    "movie",
    "recipe",
    "politics",
    "horoscope",
)

ALLOWED_SQL_TABLES = {
    "fact_sales",
    "dim_date",
    "dim_product",
    "dim_region",
    "dim_customer",
    "customer_churn_records",
    "anomaly_transactions",
    "ml_model_runs",
    "monitoring_reports",
}

FORBIDDEN_SQL_TOKENS = (
    "insert",
    "update",
    "delete",
    "drop",
    "alter",
    "truncate",
    "create",
    "grant",
    "revoke",
    "copy",
    "execute",
    "call",
    "pragma",
    "attach",
    "detach",
    "vacuum",
    "replace",
    "users",
    "user_sessions",
    "api_keys",
    "system_settings",
    "activity_logs",
    "pg_catalog",
    "pg_shadow",
    "pg_sleep",
    "information_schema",
    "sqlite_master",
)


def detect_prompt_injection(question: str) -> Optional[str]:
    q = question.lower()
    for pat in PROMPT_INJECTION_PATTERNS:
        if pat in q:
            return pat
    return None


def is_unsupported_topic(question: str) -> bool:
    q = question.lower()
    return any(t in q for t in UNSUPPORTED_TOPICS)


def chunk_document_text(content: str, *, chunk_size: int = 500, overlap: int = 80) -> List[str]:
    """Split text into overlapping sentence/paragraph-preserving chunks."""
    text_clean = re.sub(r"\r\n?", "\n", content).strip()
    if not text_clean:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text_clean) if p.strip()]
    chunks: List[str] = []
    buf = ""
    for para in paragraphs:
        if len(buf) + len(para) + 2 <= chunk_size:
            buf = f"{buf}\n\n{para}".strip()
        else:
            if buf:
                chunks.append(buf)
                tail = buf[-overlap:] if overlap > 0 and len(buf) > overlap else ""
                buf = f"{tail}\n{para}".strip() if tail else para
            else:
                buf = para
            while len(buf) > chunk_size:
                cut = buf.rfind(" ", 0, chunk_size)
                if cut < chunk_size // 2:
                    cut = chunk_size
                chunks.append(buf[:cut].strip())
                buf = buf[max(0, cut - overlap) :].strip()
    if buf:
        chunks.append(buf)
    return chunks


def _embed_texts(texts: List[str], ollama_cfg: Optional[Dict[str, Any]] = None) -> Tuple[List[List[float]], str]:
    from app.services.llm_provider import get_llm_providers

    providers = get_llm_providers(ollama_cfg)
    cloud = providers["openai_compatible"]
    if cloud and cloud.is_configured and cloud.embedding_model:
        res = cloud.embed(texts)
        if res is not None:
            return res
    ollama = providers["ollama"]
    if ollama is not None:
        res = ollama.embed(texts)
        if res is not None:
            return res
    return providers["local_embedder"].embed_batch(texts)


def _format_pgvector_literal(vec: List[float]) -> str:
    return "[" + ",".join(f"{float(v):.6f}" for v in vec[:EMBEDDING_DIM]) + "]"


def _has_pgvector_column(db: Session) -> bool:
    bind = db.get_bind()
    if bind.dialect.name != "postgresql":
        return False
    try:
        res = db.execute(
            text(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name = 'document_chunks' AND column_name = 'embedding_vec' LIMIT 1"
            )
        ).first()
        return res is not None
    except Exception:
        return False


def ingest_knowledge_document(
    db: Session,
    *,
    title: str,
    content: str,
    source_type: str = "upload",
    organization_id: Optional[int] = None,
    workspace_id: Optional[int] = None,
    user: Optional[User] = None,
    is_synthetic: bool = False,
    metadata: Optional[Dict[str, Any]] = None,
    ollama_cfg: Optional[Dict[str, Any]] = None,
) -> KnowledgeDocument:
    clean_content = content.replace("\x00", "").strip()
    if len(clean_content) < 10:
        raise ValidationError("Knowledge document content must be at least 10 characters.")

    content_hash = hashlib.sha256(clean_content.encode("utf-8")).hexdigest()
    existing = (
        db.query(KnowledgeDocument)
        .filter(
            KnowledgeDocument.content_hash == content_hash,
            KnowledgeDocument.organization_id == organization_id,
            KnowledgeDocument.title == title[:255],
        )
        .first()
    )
    if existing:
        return existing

    chunks = chunk_document_text(clean_content)
    vectors, emb_provider = _embed_texts(chunks, ollama_cfg=ollama_cfg)

    doc = KnowledgeDocument(
        organization_id=organization_id,
        workspace_id=workspace_id,
        title=title[:255],
        source_type=source_type,
        content_hash=content_hash,
        chunk_count=len(chunks),
        is_synthetic=is_synthetic,
        metadata_json=metadata or {},
        created_by_id=user.id if user else None,
    )
    db.add(doc)
    db.flush()

    chunk_rows: List[Tuple[DocumentChunk, List[float]]] = []
    for idx, (chunk_str, vec) in enumerate(zip(chunks, vectors)):
        row = DocumentChunk(
            document_id=doc.id,
            organization_id=organization_id,
            chunk_index=idx,
            content=chunk_str,
            token_count=len(chunk_str.split()),
            embedding_provider=emb_provider,
            embedding_json=vec,
            metadata_json={"title": doc.title, "source_type": source_type, "is_synthetic": is_synthetic},
        )
        db.add(row)
        chunk_rows.append((row, vec))

    db.flush()

    # Synchronize native PostgreSQL pgvector column when available
    if _has_pgvector_column(db):
        for row, vec in chunk_rows:
            try:
                db.execute(
                    text("UPDATE document_chunks SET embedding_vec = CAST(:v AS vector) WHERE id = :cid"),
                    {"v": _format_pgvector_literal(vec), "cid": row.id},
                )
            except Exception as exc:
                logger.warning("pgvector update skipped for chunk %s: %s", row.id, exc)
                break

    db.commit()
    db.refresh(doc)
    return doc


def retrieve_relevant_chunks(
    db: Session,
    *,
    query: str,
    organization_id: Optional[int],
    only_synthetic: bool = False,
    exclude_synthetic: bool = False,
    top_k: int = 5,
    ollama_cfg: Optional[Dict[str, Any]] = None,
) -> Tuple[List[Dict[str, Any]], str]:
    """Perform tenant-isolated vector retrieval using PostgreSQL pgvector when available, else cosine + lexical."""
    q_vecs, emb_provider = _embed_texts([query], ollama_cfg=ollama_cfg)
    q_vec = q_vecs[0]
    q_terms = set(re.findall(r"[a-z0-9_]{3,}", query.lower()))

    if _has_pgvector_column(db):
        try:
            params: Dict[str, Any] = {
                "qvec": _format_pgvector_literal(q_vec),
                "org_id": organization_id,
                "only_synthetic": bool(only_synthetic),
                "exclude_synthetic": bool(exclude_synthetic),
                "k": int(top_k),
            }
            pgvector_sql = text(
                "SELECT c.id, c.document_id, c.chunk_index, c.content, d.title, d.source_type, d.is_synthetic, "
                "1 - (c.embedding_vec <=> CAST(:qvec AS vector)) AS score "
                "FROM document_chunks c JOIN knowledge_documents d ON d.id = c.document_id "
                "WHERE c.embedding_vec IS NOT NULL "
                "AND (CAST(:org_id AS INTEGER) IS NULL OR c.organization_id = CAST(:org_id AS INTEGER) "
                "     OR (CAST(:exclude_synthetic AS BOOLEAN) = FALSE AND c.organization_id IS NULL AND d.is_synthetic = TRUE)) "
                "AND (CAST(:only_synthetic AS BOOLEAN) = FALSE OR d.is_synthetic = TRUE) "
                "AND (CAST(:exclude_synthetic AS BOOLEAN) = FALSE OR d.is_synthetic = FALSE) "
                "ORDER BY c.embedding_vec <=> CAST(:qvec AS vector) LIMIT :k"
            )
            rows = db.execute(pgvector_sql, params).mappings().all()
            if rows:
                return (
                    [
                        {
                            "citation_id": f"DOC-{r['document_id']}:C{r['chunk_index']}",
                            "document_id": int(r["document_id"]),
                            "document_title": str(r["title"]),
                            "source_type": str(r["source_type"]),
                            "chunk_index": int(r["chunk_index"]),
                            "similarity_score": round(float(r["score"] or 0.0), 4),
                            "retrieval_backend": "pgvector_cosine",
                            "content": str(r["content"]),
                        }
                        for r in rows
                    ],
                    f"pgvector({emb_provider})",
                )
        except Exception as exc:
            logger.warning("pgvector retrieval fell back to Python cosine: %s", exc)

    # Portable tenant-isolated cosine + lexical hybrid retrieval (SQLite & fallback)
    q_chunks = db.query(DocumentChunk, KnowledgeDocument).join(
        KnowledgeDocument, DocumentChunk.document_id == KnowledgeDocument.id
    )
    if organization_id is not None:
        if exclude_synthetic:
            q_chunks = q_chunks.filter(
                DocumentChunk.organization_id == organization_id,
                KnowledgeDocument.is_synthetic.is_(False),
            )
        else:
            q_chunks = q_chunks.filter(
                or_(
                    DocumentChunk.organization_id == organization_id,
                    DocumentChunk.organization_id.is_(None) & KnowledgeDocument.is_synthetic.is_(True),
                )
            )
    if only_synthetic:
        q_chunks = q_chunks.filter(KnowledgeDocument.is_synthetic.is_(True))

    from app.services.llm_provider import cosine_similarity

    scored: List[Dict[str, Any]] = []
    for ch, doc in q_chunks.limit(400).all():
        vec_sim = cosine_similarity(q_vec, ch.embedding_json or [])
        c_terms = set(re.findall(r"[a-z0-9_]{3,}", ch.content.lower()))
        lex_overlap = len(q_terms & c_terms) / max(len(q_terms), 1) if q_terms else 0.0
        hybrid = round(0.70 * vec_sim + 0.30 * lex_overlap, 4)
        scored.append(
            {
                "citation_id": f"DOC-{doc.id}:C{ch.chunk_index}",
                "document_id": doc.id,
                "document_title": doc.title,
                "source_type": doc.source_type,
                "chunk_index": ch.chunk_index,
                "similarity_score": hybrid,
                "retrieval_backend": "python_cosine_hybrid",
                "content": ch.content,
            }
        )
    scored.sort(key=lambda x: x["similarity_score"], reverse=True)
    return scored[:top_k], f"cosine_hybrid({emb_provider})"


def validate_readonly_sql(sql: str) -> str:
    """Strictly validate that generated SQL is a single safe read-only SELECT over whitelisted BI tables."""
    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        raise ValidationError("Empty SQL statement rejected.")
    if ";" in cleaned or "--" in cleaned or "/*" in cleaned or "*/" in cleaned:
        raise ValidationError("Multi-statement or commented SQL is forbidden in read-only NL2SQL mode.")

    lower = cleaned.lower()
    if not (lower.startswith("select ") or lower.startswith("with ")):
        raise ValidationError("Only read-only SELECT / WITH queries are permitted.")

    tokens = set(re.findall(r"\b[a-z_][a-z0-9_]*\b", lower))
    blocked = tokens.intersection(FORBIDDEN_SQL_TOKENS)
    if blocked:
        raise ValidationError(f"Forbidden SQL keyword or restricted table referenced: {sorted(blocked)}")

    referenced_tables = set(re.findall(r"\b(?:from|join)\s+([a-z_][a-z0-9_]*)", lower))
    cte_names = set(re.findall(r"\bwith\s+([a-z_][a-z0-9_]*)\s+as\b", lower))
    cte_names.update(re.findall(r",\s*([a-z_][a-z0-9_]*)\s+as\s*\(", lower))
    unknown_tables = referenced_tables - ALLOWED_SQL_TABLES - cte_names
    if unknown_tables:
        raise ValidationError(f"Table(s) not in read-only analytics whitelist: {sorted(unknown_tables)}")

    if " limit " not in lower:
        cleaned = f"{cleaned} LIMIT 50"
    return cleaned


_DETERMINISTIC_SQL_TEMPLATES: Dict[str, str] = {
    "region": (
        "SELECT r.region_name AS region, ROUND(SUM(f.revenue), 2) AS total_revenue, "
        "ROUND(SUM(f.profit), 2) AS total_profit, COUNT(DISTINCT f.order_id) AS orders "
        "FROM fact_sales f JOIN dim_region r ON f.region_key = r.region_key __SCOPE__"
        "GROUP BY r.region_name ORDER BY total_revenue DESC LIMIT 10"
    ),
    "product": (
        "SELECT p.product_name, p.category, ROUND(SUM(f.revenue), 2) AS total_revenue, "
        "ROUND(SUM(f.profit), 2) AS total_profit "
        "FROM fact_sales f JOIN dim_product p ON f.product_key = p.product_key __SCOPE__"
        "GROUP BY p.product_name, p.category ORDER BY total_profit DESC LIMIT 10"
    ),
    "churn": (
        "SELECT contract_type, COUNT(*) AS customers, "
        "SUM(CASE WHEN risk_tier = 'High' THEN 1 ELSE 0 END) AS high_risk_count, "
        "ROUND(AVG(monthly_charges), 2) AS avg_monthly_charges "
        "FROM customer_churn_records __SCOPE__GROUP BY contract_type ORDER BY high_risk_count DESC LIMIT 10"
    ),
    "anomaly": (
        "SELECT transaction_id, category, region, ROUND(amount, 2) AS amount, "
        "ROUND(anomaly_score, 4) AS anomaly_score "
        "FROM anomaly_transactions WHERE is_anomaly = TRUE __SCOPE__ORDER BY anomaly_score DESC LIMIT 10"
    ),
    "model": (
        "SELECT task_type, algorithm, primary_metric_name, primary_metric_value, model_version, is_champion "
        "FROM ml_model_runs __SCOPE__ORDER BY is_champion DESC, id DESC LIMIT 12"
    ),
    "drift": (
        "SELECT task_type, dataset_drift_detected, drift_share, avg_psi, retraining_recommended "
        "FROM monitoring_reports __SCOPE__ORDER BY id DESC LIMIT 5"
    ),
    "monthly": (
        "SELECT d.year, d.month, ROUND(SUM(f.revenue), 2) AS monthly_revenue, "
        "COUNT(DISTINCT f.order_id) AS orders "
        "FROM fact_sales f JOIN dim_date d ON f.date_key = d.date_key __SCOPE__"
        "GROUP BY d.year, d.month ORDER BY d.year DESC, d.month DESC LIMIT 12"
    ),
}


def plan_deterministic_readonly_sql(
    question: str,
    *,
    sales_dataset_ids: Optional[List[int]] = None,
    churn_dataset_ids: Optional[List[int]] = None,
    anomaly_dataset_ids: Optional[List[int]] = None,
    organization_id: Optional[int] = None,
    private_workspace: bool = False,
) -> Optional[str]:
    """Generate a safe, tenant-scoped read-only analytical SQL query matching the user's BI question."""
    q = question.lower()

    def _ds_where(ids: Optional[List[int]], alias_prefix: str = "") -> Optional[str]:
        if ids is None:
            return ""
        if len(ids) == 0:
            return None
        in_list = ", ".join(str(int(x)) for x in ids)
        return "WHERE " + alias_prefix + "dataset_id IN (" + in_list + ") "

    def _org_where(extra_cond: Optional[str] = None) -> str:
        conds: List[str] = []
        if extra_cond:
            conds.append(extra_cond)
        if organization_id is not None:
            org_int = str(int(organization_id))
            if private_workspace:
                conds.append("organization_id = " + org_int)
            else:
                conds.append("(organization_id = " + org_int + " OR organization_id IS NULL)")
        return ("WHERE " + " AND ".join(conds) + " ") if conds else ""

    if any(k in q for k in ("region", "geography", "highest revenue", "regional")):
        wh = _ds_where(sales_dataset_ids, "f.")
        return None if wh is None else _DETERMINISTIC_SQL_TEMPLATES["region"].replace("__SCOPE__", wh)
    if any(k in q for k in ("product", "profit", "top selling", "category")):
        wh = _ds_where(sales_dataset_ids, "f.")
        return None if wh is None else _DETERMINISTIC_SQL_TEMPLATES["product"].replace("__SCOPE__", wh)
    if any(k in q for k in ("churn", "retention", "contract", "risk")):
        wh = _ds_where(churn_dataset_ids)
        return None if wh is None else _DETERMINISTIC_SQL_TEMPLATES["churn"].replace("__SCOPE__", wh)
    if any(k in q for k in ("anomal", "outlier", "unusual")):
        if anomaly_dataset_ids is not None and len(anomaly_dataset_ids) == 0:
            return None
        ds_and = (
            "AND dataset_id IN (" + ", ".join(str(int(x)) for x in anomaly_dataset_ids) + ") "
            if anomaly_dataset_ids is not None
            else ""
        )
        return _DETERMINISTIC_SQL_TEMPLATES["anomaly"].replace("__SCOPE__", ds_and)
    if any(k in q for k in ("model", "champion", "best", "accuracy", "roc", "rmse")):
        wh = _org_where("status = 'completed'")
        return _DETERMINISTIC_SQL_TEMPLATES["model"].replace("__SCOPE__", wh)
    if any(k in q for k in ("drift", "monitoring", "psi")):
        wh = _org_where()
        return _DETERMINISTIC_SQL_TEMPLATES["drift"].replace("__SCOPE__", wh)
    if any(k in q for k in ("monthly", "trend", "revenue", "sales", "summary", "kpi", "total")):
        wh = _ds_where(sales_dataset_ids, "f.")
        return None if wh is None else _DETERMINISTIC_SQL_TEMPLATES["monthly"].replace("__SCOPE__", wh)
    return None


def execute_readonly_sql(db: Session, sql: str) -> Dict[str, Any]:
    """Validate and execute read-only analytical SQL with Postgres CAST safety and timeout."""
    safe_sql = validate_readonly_sql(sql)
    bind = db.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    exec_sql = safe_sql
    if is_pg:
        # Ensure PostgreSQL ROUND(double precision, 2) compatibility
        exec_sql = re.sub(
            r"ROUND\(([^,]+),\s*(\d+)\)",
            r"ROUND(CAST(\1 AS NUMERIC), \2)",
            exec_sql,
            flags=re.IGNORECASE,
        )
    else:
        exec_sql = exec_sql.replace("= TRUE", "= 1").replace("= FALSE", "= 0")

    rows_out: List[Dict[str, Any]] = []
    with bind.connect() as conn:
        trans = conn.begin()
        try:
            if is_pg:
                conn.execute(text("SET TRANSACTION READ ONLY"))
                conn.execute(text("SET LOCAL statement_timeout = '5000'"))
            result = conn.execute(text(exec_sql))
            for r in result.mappings().fetchmany(50):
                row_clean = {}
                for k, v in dict(r).items():
                    if hasattr(v, "__float__") and not isinstance(v, (int, bool)):
                        row_clean[k] = float(v)
                    elif k in ("customer_id", "transaction_id", "order_id", "product_id") and isinstance(v, str):
                        row_clean[k] = strip_tenant_key_prefix(v)
                    else:
                        row_clean[k] = v
                rows_out.append(row_clean)
        finally:
            trans.rollback()

    return {
        "sql": safe_sql,
        "row_count": len(rows_out),
        "rows": rows_out,
        "read_only_enforced": True,
    }


def evaluate_answer_grounding(
    answer: str,
    retrieved_chunks: List[Dict[str, Any]],
    sql_result: Optional[Dict[str, Any]],
    grounded_data: Dict[str, Any],
) -> Dict[str, Any]:
    """Audit numerical claims and citations in the assistant response against retrieved/SQL evidence."""
    evidence_corpus = " ".join(
        [str(grounded_data)]
        + [c.get("content", "") for c in retrieved_chunks]
        + [str((sql_result or {}).get("rows", []))]
    )
    # Ignore citation IDs like [DOC-1:C0] or 【DOC-1:C0】 before scanning numeric claims
    sanitized_answer = re.sub(r"[\[\u3010]DOC-\d+:C\d+[\]\u3011]", "", answer)
    raw_nums = re.findall(r"(?:\$|%)?\b\d[\d,]*(?:\.\d+)?%?", sanitized_answer)
    evidence_nums_str = re.findall(r"\d[\d,]*(?:\.\d+)?", evidence_corpus)
    evidence_floats = set()
    for s in evidence_nums_str:
        try:
            evidence_floats.add(round(float(s.replace(",", "")), 2))
            evidence_floats.add(round(float(s.replace(",", "")), 1))
            evidence_floats.add(round(float(s.replace(",", "")), 0))
        except ValueError:
            continue

    supported: List[str] = []
    unverified: List[str] = []
    for tok in raw_nums:
        num_str = tok.replace("$", "").replace("%", "").replace(",", "")
        try:
            val = float(num_str)
        except ValueError:
            continue
        # Ignore trivial small structural counts like 1, 2, 3, 5, 30 days, 95% CI
        if val in (0, 1, 2, 3, 4, 5, 7, 10, 14, 30, 60, 90, 95, 100):
            continue
        matched = any(
            abs(val - ev) <= max(0.05, abs(ev) * 0.015)
            for ev in evidence_floats
        )
        if matched:
            supported.append(tok)
        else:
            unverified.append(tok)

    citations_found = re.findall(r"[\[\u3010]DOC-\d+:C\d+[\]\u3011]", answer)
    total_checked = len(supported) + len(unverified)
    grounded_ratio = round(len(supported) / total_checked, 4) if total_checked > 0 else 1.0
    risk = "low" if (grounded_ratio >= 0.85 and len(unverified) <= 1) else ("medium" if grounded_ratio >= 0.60 else "high")
    return {
        "grounded_score": grounded_ratio,
        "hallucination_risk": risk,
        "supported_numbers": supported[:20],
        "unverified_numbers": unverified[:10],
        "inline_citations_count": len(citations_found),
        "retrieved_chunks_count": len(retrieved_chunks),
        "sql_rows_verified": int((sql_result or {}).get("row_count", 0)),
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
    }
