from fastapi import Request, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import httpx
import redis
import json
from typing import Dict, Optional
import os

# Инициализация Redis
redis_client = redis.Redis.from_url(
    os.getenv("REDIS_URL", "redis://localhost:6379/0")
)

# Инициализация HTTP клиента
http_client = httpx.AsyncClient(timeout=10.0)

security = HTTPBearer()

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    request: Request = None
) -> Dict:
    """
    Проверяет JWT токен и CSRF токен, возвращает данные пользователя.
    """
    token = credentials.credentials
    
    # Получаем CSRF токен
    csrf_token = request.headers.get("X-CSRF-Token")
    if not csrf_token:
        raise HTTPException(
            status_code=401, 
            detail="CSRF token required"
        )
    
    # Проверяем токен через auth-service
    user_data = await validate_token_with_auth_service(token, csrf_token)
    
    # Сохраняем данные пользователя в request state
    request.state.user_id = user_data.get("user_id")
    request.state.role = user_data.get("role")
    request.state.company_id = user_data.get("company_id")
    request.state.email = user_data.get("email")
    
    return user_data

async def validate_token_with_auth_service(token: str, csrf_token: str) -> Dict:
    """
    Проверяет токен через auth-service.
    """
    auth_service_url = os.getenv("AUTH_SERVICE_URL", "http://auth-service:8000")
    
    try:
        # Проверяем токен через /profile endpoint
        response = await http_client.get(
            f"{auth_service_url}/profile",
            headers={
                "Authorization": f"Bearer {token}",
                "X-CSRF-Token": csrf_token,
                "Content-Type": "application/json"
            }
        )
        
        if response.status_code != 200:
            raise HTTPException(
                status_code=401,
                detail="Invalid token"
            )
        
        user_data = response.json()
        
        # Проверяем CSRF токен в Redis
        await validate_csrf_token(user_data.get("user_id"), csrf_token)
        
        return user_data
        
    except httpx.RequestError as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to validate token: {str(e)}"
        )

async def validate_csrf_token(user_id: str, csrf_token: str) -> None:
    """
    Проверяет CSRF токен в Redis.
    """
    try:
        stored_token = redis_client.get(f"csrf:{user_id}")
        if not stored_token:
            raise HTTPException(
                status_code=401,
                detail="CSRF token not found"
            )
        
        if stored_token.decode() != csrf_token:
            raise HTTPException(
                status_code=401,
                detail="CSRF token mismatch"
            )
            
    except redis.RedisError as e:
        raise HTTPException(
            status_code=500,
            detail=f"Redis error: {str(e)}"
        )

def require_role(required_role: str):
    """
    Декоратор для проверки роли пользователя.
    """
    def role_checker(user_data: Dict = Depends(get_current_user)):
        if user_data.get("role") != required_role:
            raise HTTPException(
                status_code=403,
                detail="Insufficient permissions"
            )
        return user_data
    return role_checker

def require_company():
    """
    Декоратор для проверки принадлежности к компании.
    """
    def company_checker(user_data: Dict = Depends(get_current_user)):
        company_id = user_data.get("company_id")
        if not company_id:
            raise HTTPException(
                status_code=400,
                detail="Company ID is required"
            )
        return user_data
    return company_checker 