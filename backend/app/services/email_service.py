"""Transactional email delivery adapter (Resend Free API, SMTP, or dev/test capture outbox)."""

import smtplib
import threading
from collections import deque
from email.message import EmailMessage
from typing import Any, Deque, Dict, List

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("predictiq.email")

_OUTBOX_LOCK = threading.Lock()
_DEV_OUTBOX: Deque[Dict[str, Any]] = deque(maxlen=50)


def get_dev_email_outbox() -> List[Dict[str, Any]]:
    """Return captured emails strictly in development/test environments."""
    with _OUTBOX_LOCK:
        return list(_DEV_OUTBOX)


def clear_dev_email_outbox() -> None:
    with _OUTBOX_LOCK:
        _DEV_OUTBOX.clear()


def get_email_provider_status() -> Dict[str, Any]:
    """Return non-sensitive transactional email delivery readiness."""
    settings = get_settings()
    if settings.RESEND_API_KEY:
        return {"configured": True, "provider": "resend", "from_email": settings.SMTP_FROM_EMAIL}
    if settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD:
        return {
            "configured": True,
            "provider": "smtp",
            "host": settings.SMTP_HOST,
            "port": settings.SMTP_PORT,
            "from_email": settings.SMTP_FROM_EMAIL,
        }
    mode = "dev_outbox" if settings.APP_ENV.lower() in ("development", "local", "test") else "unconfigured"
    return {"configured": False, "provider": mode, "from_email": settings.SMTP_FROM_EMAIL}


def send_transactional_email(
    *,
    to_email: str,
    subject: str,
    text_body: str,
    token_meta: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    """Deliver verification/reset email via Resend Free API, SMTP, or safe dev/test capture."""
    settings = get_settings()

    if settings.RESEND_API_KEY:
        try:
            import httpx

            with httpx.Client(timeout=8.0) as client:
                resp = client.post(
                    "https://api.resend.com/emails",
                    headers={
                        "Authorization": f"Bearer {settings.RESEND_API_KEY}",
                        "User-Agent": "PredictIQ-Enterprise/2.0",
                    },
                    json={
                        "from": settings.SMTP_FROM_EMAIL,
                        "to": [to_email],
                        "subject": subject,
                        "text": text_body,
                    },
                )
                resp.raise_for_status()
            return {"delivered": True, "provider": "resend"}
        except Exception as exc:
            logger.warning("Resend email delivery failed: %s", exc)

    if settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD:
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = settings.SMTP_FROM_EMAIL
            msg["To"] = to_email
            msg.set_content(text_body)
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=8) as server:
                server.starttls()
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)
            return {"delivered": True, "provider": "smtp"}
        except Exception as exc:
            logger.warning("SMTP email delivery failed: %s", exc)

    if settings.APP_ENV.lower() in ("development", "local", "test"):
        with _OUTBOX_LOCK:
            _DEV_OUTBOX.append(
                {
                    "to": to_email,
                    "subject": subject,
                    "text": text_body,
                    "meta": token_meta or {},
                }
            )
        return {"delivered": False, "provider": "dev_outbox"}

    logger.info("No external email provider configured; email queued logically for %s", to_email)
    return {"delivered": False, "provider": "unconfigured"}
