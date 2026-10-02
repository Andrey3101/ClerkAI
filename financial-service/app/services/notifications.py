"""Отправка уведомлений через notification-service (ошибки только логируются)."""

from __future__ import annotations

import logging
import uuid

import httpx

from app.config import get_settings

TIMEOUT_SECONDS = 10.0

logger = logging.getLogger(__name__)


async def send_notification(
    user_id: uuid.UUID,
    company_id: uuid.UUID,
    title: str,
    message: str,
    type_: str = "finance",
    link: str | None = "/finance",
) -> None:
    settings = get_settings()
    url = f"{settings.notification_service_url.rstrip('/')}/api/internal/notifications"
    payload = {
        "user_id": str(user_id),
        "company_id": str(company_id),
        "title": title,
        "message": message,
        "type": type_,
        "link": link,
    }
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            response = await client.post(url, json=payload, headers={"X-Service-Token": settings.service_token})
    except httpx.HTTPError as exc:
        logger.warning("Уведомление «%s» не отправлено: %s", title, type(exc).__name__)
        return
    except Exception:
        logger.exception("Уведомление «%s» не отправлено: непредвиденная ошибка", title)
        return
    if response.status_code >= 400:
        logger.warning("Уведомление «%s» не отправлено: notification-service HTTP %s", title, response.status_code)
