"""AI Business Assistant endpoints."""

from typing import Any, Dict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.ml import AssistantQueryRequest, AssistantResponse
from app.services import assistant_service

router = APIRouter(prefix="/assistant", tags=["AI Assistant"])


@router.get("/status")
def assistant_status(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return {
        "ollama": assistant_service.check_ollama_availability(db),
        "fallback_engine": "deterministic_rule_based_analyst",
        "suggested_questions": assistant_service.SUGGESTED_QUESTIONS,
    }


@router.post("/query", response_model=AssistantResponse)
def ask_assistant(
    payload: AssistantQueryRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AssistantResponse:
    return AssistantResponse(
        **assistant_service.query_business_assistant(
            db, question=payload.question, use_ollama=payload.use_ollama
        )
    )
