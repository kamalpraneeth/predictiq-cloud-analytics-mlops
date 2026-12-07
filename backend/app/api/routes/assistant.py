"""Generative AI Assistant, Tenant-Aware RAG (pgvector), NL2SQL, and Conversation History routes."""

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import assert_tenant_resource_access, get_current_user, require_roles, require_scope
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.core.rate_limiter import inference_rate_limiter
from app.models.rag import AssistantConversation, AssistantMessage, KnowledgeDocument
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.ml import (
    AssistantQueryRequest,
    AssistantResponse,
    KnowledgeDocumentCreate,
    NL2SQLRequest,
    SemanticSearchRequest,
)
from app.services import assistant_service, rag_service
from app.services.tenant_scope import (
    is_demo_or_viewer,
    org_has_cleaned_private_datasets,
    resolve_scoped_dataset_ids,
)

router = APIRouter(prefix="/assistant", tags=["Generative AI & RAG"])


def _extract_client_ip(request: Request) -> str:
    xff = (request.headers.get("x-forwarded-for") or "").strip()
    if xff:
        return xff.split(",")[0].strip() or "unknown"
    return request.client.host if request.client else "local"


def _enforce_assistant_rate_limit(request: Request, user: User, bucket: str) -> None:
    """Protect cloud LLM free-tier quotas with stricter public demo limits and global hourly caps."""
    settings = get_settings()
    client_ip = _extract_client_ip(request)
    is_demo = user.email == "demo@predictiq.ai" or user.role == "viewer"
    if is_demo:
        inference_rate_limiter.check_and_record_custom(
            f"demo:{bucket}:{client_ip}",
            max_attempts=settings.DEMO_ASSISTANT_RATE_LIMIT_MAX_ATTEMPTS,
            window_seconds=60,
        )
        inference_rate_limiter.check_and_record_custom(
            f"demo_global_hr:{bucket}",
            max_attempts=settings.DEMO_ASSISTANT_HOURLY_LIMIT,
            window_seconds=3600,
        )
    else:
        inference_rate_limiter.check_and_record_custom(
            f"assistant:{bucket}:{client_ip}:{user.id}",
            max_attempts=settings.ASSISTANT_RATE_LIMIT_MAX_ATTEMPTS,
            window_seconds=60,
        )


@router.get("/status")
def assistant_status(
    user: User = Depends(require_scope("assistant:read")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return assistant_service.get_assistant_capabilities(db, user=user)


@router.post("/query", response_model=AssistantResponse)
def ask_assistant(
    payload: AssistantQueryRequest,
    request: Request,
    user: User = Depends(require_scope("assistant:read")),
    db: Session = Depends(get_db),
) -> AssistantResponse:
    _enforce_assistant_rate_limit(request, user, "query")
    return AssistantResponse(
        **assistant_service.query_business_assistant(
            db,
            question=payload.question,
            use_ollama=payload.use_ollama,
            user=user,
            conversation_id=payload.conversation_id,
            include_sql=payload.include_sql,
        )
    )


@router.post("/summarize", response_model=AssistantResponse)
def generate_executive_summary(
    request: Request,
    use_ollama: bool = True,
    user: User = Depends(require_scope("assistant:read")),
    db: Session = Depends(get_db),
) -> AssistantResponse:
    _enforce_assistant_rate_limit(request, user, "summarize")
    prompt = (
        "Provide a concise executive analytical summary covering total revenue, leading region, "
        "next 30-day revenue forecast with uncertainty note, high-risk churn accounts, anomalies, and drift status."
    )
    return AssistantResponse(
        **assistant_service.query_business_assistant(
            db, question=prompt, use_ollama=use_ollama, user=user, include_sql=True
        )
    )


@router.post("/documents", status_code=status.HTTP_201_CREATED)
def ingest_document(
    payload: KnowledgeDocumentCreate,
    user: User = Depends(require_roles(["admin", "analyst"])),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    doc = rag_service.ingest_knowledge_document(
        db,
        title=payload.title,
        content=payload.content,
        source_type=payload.source_type,
        organization_id=user.organization_id,
        workspace_id=user.workspace_id,
        user=user,
        is_synthetic=False,
        ollama_cfg=assistant_service._get_ollama_config(db),
    )
    return {
        "id": doc.id,
        "title": doc.title,
        "source_type": doc.source_type,
        "chunk_count": doc.chunk_count,
        "content_hash": doc.content_hash,
        "organization_id": doc.organization_id,
        "created_at": doc.created_at.isoformat(),
    }


@router.post("/documents/sync")
def sync_knowledge_base(
    user: User = Depends(require_roles(["admin", "analyst"])),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return assistant_service.sync_platform_knowledge_base(db, user=user)


@router.get("/documents")
def list_documents(
    user: User = Depends(require_scope("assistant:read")),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    q = db.query(KnowledgeDocument)
    if user.email == "demo@predictiq.ai" or user.role == "viewer":
        q = q.filter(KnowledgeDocument.is_synthetic.is_(True))
    if user.organization_id is not None:
        q = q.filter(
            or_(
                KnowledgeDocument.organization_id == user.organization_id,
                KnowledgeDocument.organization_id.is_(None) & KnowledgeDocument.is_synthetic.is_(True),
            )
        )
    return [
        {
            "id": d.id,
            "title": d.title,
            "source_type": d.source_type,
            "chunk_count": d.chunk_count,
            "is_synthetic": d.is_synthetic,
            "organization_id": d.organization_id,
            "created_at": d.created_at.isoformat(),
        }
        for d in q.order_by(KnowledgeDocument.created_at.desc()).all()
    ]


@router.delete("/documents/{doc_id}", response_model=MessageResponse)
def delete_document(
    doc_id: int,
    user: User = Depends(require_roles(["admin", "analyst"])),
    db: Session = Depends(get_db),
) -> MessageResponse:
    doc = db.query(KnowledgeDocument).filter(KnowledgeDocument.id == doc_id).first()
    if not doc:
        raise NotFoundError(f"Knowledge document id={doc_id} not found.")
    assert_tenant_resource_access(
        user, doc.organization_id, is_synthetic=doc.is_synthetic, resource_label="knowledge document"
    )
    db.delete(doc)
    db.commit()
    return MessageResponse(message=f"Knowledge document #{doc_id} deleted.")


@router.post("/search")
def semantic_search(
    payload: SemanticSearchRequest,
    user: User = Depends(require_scope("assistant:read")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    only_syn = is_demo_or_viewer(user)
    exclude_syn = (not only_syn) and org_has_cleaned_private_datasets(db, user.organization_id)
    chunks, backend = rag_service.retrieve_relevant_chunks(
        db,
        query=payload.query,
        organization_id=user.organization_id,
        only_synthetic=only_syn,
        exclude_synthetic=exclude_syn,
        top_k=payload.top_k,
        ollama_cfg=assistant_service._get_ollama_config(db),
    )
    return {"query": payload.query, "backend": backend, "results": chunks}


@router.post("/nl2sql")
def run_nl2sql(
    payload: NL2SQLRequest,
    request: Request,
    user: User = Depends(require_scope("assistant:read")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    _enforce_assistant_rate_limit(request, user, "nl2sql")
    if rag_service.detect_prompt_injection(payload.question):
        raise ValidationError("Security policy blocked unsafe input in NL2SQL request.")
    only_syn = is_demo_or_viewer(user)
    sales_ds_ids, is_private = resolve_scoped_dataset_ids(
        db, organization_id=user.organization_id, dataset_type="retail_transactions", only_synthetic=only_syn, user=user
    )
    churn_ds_ids, _ = resolve_scoped_dataset_ids(
        db, organization_id=user.organization_id, dataset_type="customer_churn", only_synthetic=only_syn, user=user
    )
    anom_ds_ids, _ = resolve_scoped_dataset_ids(
        db, organization_id=user.organization_id, dataset_type="anomaly_transactions", only_synthetic=only_syn, user=user
    )
    sql = payload.custom_sql
    if sql:
        rag_service.validate_readonly_sql(sql)
        if is_private or only_syn:
            raise ForbiddenError(
                "Custom raw SQL is disabled in tenant-isolated and demo sessions; "
                "use natural-language analytics questions."
            )
    if not sql:
        sql = rag_service.plan_deterministic_readonly_sql(
            payload.question,
            sales_dataset_ids=sales_ds_ids,
            churn_dataset_ids=churn_ds_ids,
            anomaly_dataset_ids=anom_ds_ids,
            organization_id=user.organization_id,
            private_workspace=is_private,
        )
        if not sql and not is_private and not only_syn:
            llm, _ = assistant_service._select_active_llm(db, use_ollama=True)
            sql = assistant_service._generate_llm_nl2sql(llm, payload.question) if llm else None
    if not sql:
        raise ValidationError("Could not map question to a whitelisted read-only analytics SQL query.")
    return rag_service.execute_readonly_sql(db, sql)


@router.get("/conversations")
def list_conversations(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    rows = (
        db.query(AssistantConversation)
        .filter(AssistantConversation.user_id == user.id)
        .order_by(AssistantConversation.updated_at.desc())
        .limit(25)
        .all()
    )
    return [
        {
            "conversation_id": c.conversation_id,
            "title": c.title,
            "created_at": c.created_at.isoformat(),
            "updated_at": c.updated_at.isoformat(),
        }
        for c in rows
    ]


@router.get("/conversations/{conversation_id}")
def get_conversation_messages(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    conv = (
        db.query(AssistantConversation)
        .filter(
            AssistantConversation.conversation_id == conversation_id,
            AssistantConversation.user_id == user.id,
        )
        .first()
    )
    if not conv:
        raise NotFoundError(f"Conversation '{conversation_id}' not found.")
    msgs = (
        db.query(AssistantMessage)
        .filter(AssistantMessage.conversation_id == conv.conversation_id)
        .order_by(AssistantMessage.id.asc())
        .all()
    )
    return {
        "conversation_id": conv.conversation_id,
        "title": conv.title,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "provider": m.provider,
                "model": m.model,
                "citations": m.citations_json or [],
                "sql_executed": m.sql_executed,
                "hallucination_eval": m.hallucination_eval_json,
                "latency_ms": m.latency_ms,
                "created_at": m.created_at.isoformat(),
            }
            for m in msgs
        ],
    }
