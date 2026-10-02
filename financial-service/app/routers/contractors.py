from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from app.config import get_settings
from app.schemas import ContractorCheckOut
from app.security import get_current_user
from app.services.dadata import DadataError, find_party
from app.services.inn import inn_error
from app.services.party import map_party
from app.utils import today_msk

router = APIRouter(prefix="/api/contractors", tags=["contractors"], dependencies=[Depends(get_current_user)])


@router.get("/check", response_model=ContractorCheckOut)
async def check_contractor(inn: str = Query(..., min_length=1, max_length=20)) -> dict[str, Any]:
    inn = inn.strip()
    error = inn_error(inn)
    if error:
        raise HTTPException(status_code=400, detail=error)
    api_key = get_settings().dadata_api_key
    if not api_key:
        raise HTTPException(status_code=503, detail="Проверка контрагентов не настроена")
    try:
        suggestion = await find_party(api_key, inn)
    except DadataError as exc:
        raise HTTPException(status_code=502, detail=f"Ошибка сервиса проверки контрагентов: {exc}") from exc
    if suggestion is None:
        raise HTTPException(status_code=404, detail="Организация или ИП с таким ИНН не найдены")
    return map_party(suggestion, today_msk())
