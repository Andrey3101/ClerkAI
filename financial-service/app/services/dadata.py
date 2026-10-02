"""Клиент DaData: поиск организации/ИП по ИНН (findById/party)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

FIND_PARTY_URL = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/findById/party"
TIMEOUT_SECONDS = 10.0

logger = logging.getLogger(__name__)


class DadataError(Exception):
    """Ошибка обращения к DaData (сеть, таймаут, неожиданный ответ)."""


async def find_party(api_key: str, inn: str) -> dict[str, Any] | None:
    """Первая (головная) запись по ИНН или None, если ничего не найдено."""
    headers = {
        "Authorization": f"Token {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    body = {"query": inn}
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            response = await client.post(FIND_PARTY_URL, json=body, headers=headers)
    except httpx.TimeoutException as exc:
        logger.warning("DaData: таймаут запроса")
        raise DadataError("DaData не ответила за 10 секунд") from exc
    except httpx.HTTPError as exc:
        logger.warning("DaData: сетевая ошибка %s", type(exc).__name__)
        raise DadataError("Не удалось связаться с DaData") from exc

    if response.status_code != 200:
        logger.warning("DaData: HTTP %s", response.status_code)
        if response.status_code in (401, 403):
            raise DadataError("DaData отклонила запрос: проверьте DADATA_API_KEY")
        if response.status_code == 429:
            raise DadataError("Превышен лимит запросов к DaData")
        raise DadataError(f"DaData вернула ошибку (HTTP {response.status_code})")

    try:
        payload = response.json()
    except ValueError as exc:
        raise DadataError("DaData вернула некорректный ответ") from exc
    suggestions = payload.get("suggestions") if isinstance(payload, dict) else None
    if not isinstance(suggestions, list):
        raise DadataError("DaData вернула некорректный ответ")
    items = [item for item in suggestions if isinstance(item, dict)]
    if not items:
        return None
    # По ИНН могут вернуться головная организация и филиалы — предпочитаем головную.
    for item in items:
        data = item.get("data")
        if isinstance(data, dict) and data.get("branch_type") == "MAIN":
            return item
    return items[0]
