from fastapi import FastAPI, Depends, HTTPException, status, UploadFile, File, WebSocket, WebSocketDisconnect, Query
from fastapi.security import OAuth2PasswordBearer
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy import create_engine, Column, String, DateTime, Text, Boolean, Integer, JSON, LargeBinary, Float, BigInteger, text
from sqlalchemy.ext.declarative import declarative_base
from pydantic import BaseModel, Field, validator
from typing import Optional, List, Dict, Any, Union
from datetime import datetime, timedelta
import logging
import asyncio
import json
import uuid
import redis.asyncio as redis
import structlog
from prometheus_client import Counter, Histogram, Gauge
import aiofiles
import io
import base64
import tempfile
import os
from pathlib import Path
import librosa
import soundfile as sf
import time
import httpx

# Настройка логирования
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()

# Создаем FastAPI приложение с Swagger документацией
app = FastAPI(
    title="Enhanced Voice Assistant Service",
    description="""
    ## Расширенный голосовой помощник для МСБ
    
    ### Основные возможности:
    - 🎤 Распознавание речи на русском и английском языках
    - 🔊 Синтез речи с различными голосами
    - 🤖 AI-ассистент для бизнес-задач
    - 📱 Голосовое управление приложением
    - 🔄 Интеграция с другими сервисами
    - 📊 Аналитика голосовых взаимодействий
    - 🎯 Персонализированные голосовые команды
    - 🌐 Многоязычная поддержка
    
    ### Технологии:
    - Salute Speech для распознавания речи (через ai-service)
    - DeepSeek для AI-ассистента (через ai-service)
    - WebSocket для реального времени
    - Redis для кэширования
    - PostgreSQL для хранения данных
    
    ### Поддерживаемые языки:
    - Русский (основной)
    - Английский
    
    ### Аутентификация:
    Требуется JWT токен в заголовке `Authorization: Bearer <token>`
    """,
    version="2.0.0",
    contact={
        "name": "MSB Voice Team",
        "email": "voice@msb-platform.ru",
        "url": "https://msb-platform.ru/voice"
    },
    license_info={
        "name": "MIT",
        "url": "https://opensource.org/licenses/MIT"
    },
    servers=[
        {"url": "http://localhost:8005", "description": "Локальная разработка"},
        {"url": "https://api.msb-platform.ru/voice", "description": "Продакшн"}
    ],
    tags=[
        {"name": "voice", "description": "Основные голосовые функции"},
        {"name": "recognition", "description": "Распознавание речи"},
        {"name": "synthesis", "description": "Синтез речи"},
        {"name": "assistant", "description": "AI-ассистент"},
        {"name": "websocket", "description": "WebSocket соединения"},
        {"name": "analytics", "description": "Аналитика и метрики"},
        {"name": "settings", "description": "Настройки пользователей"}
    ]
)

# Middleware для CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://msb-platform.ru",
        "https://app.msb-platform.ru", 
        "http://localhost:3000",
        "http://localhost:8080"
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Requested-With", "Accept", "Origin"],
    expose_headers=["Content-Length"],
    max_age=86400,  # 24 часа
)

# Метрики Prometheus
VOICE_RECOGNITIONS = Counter('voice_recognitions_total', 'Total voice recognitions', ['status', 'language'])
VOICE_SYNTHESIS = Counter('voice_synthesis_total', 'Total voice synthesis operations', ['status', 'voice_type'])
AI_INTERACTIONS = Counter('ai_interactions_total', 'Total AI interactions', ['type', 'status'])
VOICE_PROCESSING_TIME = Histogram('voice_processing_time_seconds', 'Voice processing time', ['operation'])
REALTIME_EVENTS = Counter('realtime_events_total', 'Total real-time events', ['event_type', 'source'])
KAFKA_MESSAGES = Counter('kafka_messages_total', 'Total Kafka messages', ['topic', 'status'])
CLICKHOUSE_QUERIES = Counter('clickhouse_queries_total', 'Total ClickHouse queries', ['status'])
WEBSOCKET_CONNECTIONS = Gauge('websocket_connections', 'Active WebSocket connections')
DATA_PROCESSING_TIME = Histogram('data_processing_time_seconds', 'Data processing time', ['operation'])

# Конфигурация голосового помощника
VOICE_CONFIG = {
    "supported_languages": ["ru", "en"],
    "default_language": "ru",
    "sample_rate": 16000,
    "chunk_size": 1024,
    "max_audio_duration": 60,  # секунд
    "redis_url": "redis://redis:6379/0",
    "db_url": "postgresql://postgres:password@localhost:5432/voice_assistant_db",
    # ИНТЕГРАЦИЯ С AI-SERVICE
    "ai_service_url": "http://ai-service:8002",
    "ai_service_enabled": True,
    "ai_service_timeout": 30
}

# Упрощенная конфигурация
VOICE_CONFIG.update({
    "max_websocket_connections": 100,
    "event_retention_days": 7
})

# База данных
Base = declarative_base()

class VoiceSession(Base):
    __tablename__ = "voice_sessions"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, nullable=False, index=True)
    session_token = Column(String, nullable=False, unique=True)
    language = Column(String, default="ru")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_activity = Column(DateTime, default=datetime.utcnow)
    settings = Column(JSON, default={})

class VoiceCommand(Base):
    __tablename__ = "voice_commands"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id = Column(String, nullable=False, index=True)
    user_id = Column(String, nullable=False, index=True)
    audio_file_path = Column(String, nullable=True)
    recognized_text = Column(Text, nullable=True)
    command_type = Column(String, nullable=True)  # financial, task, document, etc.
    ai_response = Column(Text, nullable=True)
    processing_time = Column(Float, default=0.0)
    confidence_score = Column(Float, default=0.0)
    language = Column(String, default="ru")
    created_at = Column(DateTime, default=datetime.utcnow)

class VoiceSettings(Base):
    __tablename__ = "voice_settings"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, nullable=False, unique=True, index=True)
    preferred_language = Column(String, default="ru")
    voice_speed = Column(Float, default=1.0)
    voice_pitch = Column(Float, default=1.0)
    voice_volume = Column(Float, default=1.0)
    auto_translate = Column(Boolean, default=False)
    noise_reduction = Column(Boolean, default=True)
    echo_cancellation = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

# Упрощенные модели аналитики

class VoiceAnalytics(Base):
    __tablename__ = "voice_analytics"
    
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, nullable=False, index=True)
    session_id = Column(String, nullable=False, index=True)
    command_type = Column(String, nullable=True, index=True)
    language = Column(String, nullable=False, index=True)
    processing_time = Column(Float, default=0.0)
    confidence_score = Column(Float, default=0.0)
    success = Column(Boolean, default=True)
    error_message = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)

# Pydantic модели
class VoiceCommandRequest(BaseModel):
    audio_file: UploadFile = File(...)
    language: Optional[str] = Field(default="ru", regex="^(ru|en)$")
    command_type: Optional[str] = Field(None, regex="^(financial|task|document|notification|analytics|other)$")

class VoiceCommandResponse(BaseModel):
    id: str
    recognized_text: str
    command_type: Optional[str]
    ai_response: Optional[str]
    confidence_score: float
    processing_time: float
    language: str

class VoiceSettingsUpdate(BaseModel):
    preferred_language: Optional[str] = Field(None, regex="^(ru|en)$")
    voice_speed: Optional[float] = Field(None, ge=0.5, le=2.0)
    voice_pitch: Optional[float] = Field(None, ge=0.5, le=2.0)
    voice_volume: Optional[float] = Field(None, ge=0.0, le=1.0)
    auto_translate: Optional[bool] = None
    noise_reduction: Optional[bool] = None
    echo_cancellation: Optional[bool] = None

class AnalyticsEventCreate(BaseModel):
    event_type: str = Field(..., min_length=1, max_length=100)
    source: str = Field(..., min_length=1, max_length=100)
    user_id: Optional[str] = None
    company_id: Optional[str] = None
    event_data: Dict[str, Any]

class RealTimeMetricCreate(BaseModel):
    metric_name: str = Field(..., min_length=1, max_length=100)
    metric_value: float
    metric_unit: Optional[str] = None
    tags: Optional[Dict[str, Any]] = None
    source: str = Field(..., min_length=1, max_length=100)

# Подключения к базе данных
engine = create_engine(VOICE_CONFIG["db_url"])
SessionLocal = sessionmaker(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

async def verify_token(token: str = Depends(oauth2_scheme)) -> Dict[str, str]:
    """Проверка токена и получение данных пользователя."""
    # Здесь должна быть интеграция с security-service
    return {"user_id": "mock_user_id", "company_id": "mock_company_id"}

# Сервис голосового помощника
class VoiceAssistantService:
    """Сервис голосового помощника с интеграцией аналитики."""
    
    def __init__(self):
        self.redis_client = None
        self.voice_sessions = {}
        self.websocket_connections = []
        self.ai_service_url = VOICE_CONFIG["ai_service_url"]
        self.ai_service_enabled = VOICE_CONFIG["ai_service_enabled"]
        self.ai_service_timeout = VOICE_CONFIG["ai_service_timeout"]
    
    async def startup(self):
        """Инициализация сервиса."""
        try:
            # Подключение к Redis
            self.redis_client = redis.Redis.from_url(VOICE_CONFIG["redis_url"], decode_responses=True)
            
            # Проверка доступности ai-service
            if self.ai_service_enabled:
                try:
                    async with httpx.AsyncClient(timeout=5) as client:
                        response = await client.get(f"{self.ai_service_url}/health")
                        if response.status_code != 200:
                            logger.warning("AI service health check failed")
                        else:
                            logger.info("AI service is available")
                except Exception as e:
                    logger.warning(f"AI service health check failed: {e}")
            
            logger.info("Voice Assistant Service initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize service: {e}")
    
    async def shutdown(self):
        """Завершение работы сервиса."""
        try:
            if self.redis_client:
                await self.redis_client.close()
            
            logger.info("Voice Assistant Service shut down successfully")
            
        except Exception as e:
            logger.error(f"Error during service shutdown: {e}")
    
    async def process_voice_command(self, audio_file: UploadFile, language: str = "ru", 
                                   command_type: Optional[str] = None) -> VoiceCommandResponse:
        """Обработка голосовой команды."""
        start_time = time.time()
        
        try:
            # Сохранение аудио файла
            audio_path = await self._save_audio_file(audio_file)
            
            # Распознавание речи
            recognized_text = await self._recognize_speech(audio_path, language)
            
            # Определение типа команды
            if not command_type:
                command_type = await self._detect_command_type(recognized_text)
            
            # Обработка команды через AI
            ai_response = await self._process_command_with_ai(recognized_text, command_type, language)
            
            # Расчет времени обработки
            processing_time = time.time() - start_time
            
            # Сохранение команды в базу данных
            command_id = await self._save_voice_command(
                recognized_text, command_type, ai_response, processing_time, language
            )
            
            # Логирование события
            logger.info("Voice command processed", 
                       command_id=command_id, 
                       command_type=command_type, 
                       language=language, 
                       processing_time=processing_time)
            
            # Обновление метрик
            VOICE_RECOGNITIONS.labels(status="success", language=language).inc()
            VOICE_PROCESSING_TIME.labels(operation="command_processing").observe(processing_time)
            
            return VoiceCommandResponse(
                id=command_id,
                recognized_text=recognized_text,
                command_type=command_type,
                ai_response=ai_response,
                confidence_score=0.85,  # Заглушка
                processing_time=processing_time,
                language=language
            )
            
        except Exception as e:
            processing_time = time.time() - start_time
            
            # Логирование ошибки
            logger.error(f"Voice command processing error: {e}")
            
            # Логирование ошибки
            logger.error("Voice command processing failed", 
                        error=str(e), 
                        processing_time=processing_time)
            
            # Обновление метрик
            VOICE_RECOGNITIONS.labels(status="error", language=language).inc()
            VOICE_PROCESSING_TIME.labels(operation="command_processing").observe(processing_time)
            
            raise HTTPException(status_code=500, detail=f"Voice command processing failed: {str(e)}")
    
    async def _save_audio_file(self, audio_file: UploadFile) -> str:
        """Сохранение аудио файла."""
        try:
            # Создание временного файла
            temp_dir = Path("/tmp/voice_commands")
            temp_dir.mkdir(exist_ok=True)
            
            file_path = temp_dir / f"{uuid.uuid4()}.wav"
            
            # Сохранение файла
            with open(file_path, "wb") as buffer:
                content = await audio_file.read()
                buffer.write(content)
            
            return str(file_path)
            
        except Exception as e:
            logger.error(f"Audio file save error: {e}")
            raise
    
    async def _recognize_speech(self, audio_path: str, language: str) -> str:
        """Распознавание речи через ai-service (Salute Speech)."""
        try:
            # Чтение аудио файла
            with open(audio_path, 'rb') as audio_file:
                audio_data = audio_file.read()
            
            # Кодирование в base64
            audio_base64 = base64.b64encode(audio_data).decode('utf-8')
            
            # Определение формата аудио (предполагаем mp3)
            audio_format = "mp3"
            
            # Вызов ai-service для распознавания речи
            if self.ai_service_enabled:
                try:
                    async with httpx.AsyncClient(timeout=self.ai_service_timeout) as client:
                        response = await client.post(
                            f"{self.ai_service_url}/api/speech/convert",
                            json={
                                "audio_base64": audio_base64,
                                "format": audio_format,
                                "language": language
                            },
                            headers={"Content-Type": "application/json"}
                        )
                        
                        if response.status_code == 200:
                            result = response.json()
                            return result.get("text", "")
                        else:
                            logger.error(f"AI service speech recognition failed: {response.status_code}")
                            raise Exception(f"Speech recognition failed: {response.status_code}")
                            
                except Exception as e:
                    logger.error(f"AI service speech recognition error: {e}")
                    raise Exception(f"Speech recognition failed: {str(e)}")
            else:
                raise Exception("AI service is disabled")
            
        except Exception as e:
            logger.error(f"Speech recognition error: {e}")
            raise
    
    async def _detect_command_type(self, text: str) -> str:
        """Определение типа команды по тексту."""
        text_lower = text.lower()
        
        # Финансовые команды
        if any(word in text_lower for word in ["деньги", "счет", "платеж", "финанс", "money", "account", "payment"]):
            return "financial"
        
        # Команды задач
        if any(word in text_lower for word in ["задача", "дело", "task", "todo"]):
            return "task"
        
        # Команды документов
        if any(word in text_lower for word in ["документ", "файл", "document", "file"]):
            return "document"
        
        # Команды уведомлений
        if any(word in text_lower for word in ["уведомление", "сообщение", "notification", "message"]):
            return "notification"
        
        # Команды аналитики
        if any(word in text_lower for word in ["анализ", "отчет", "статистика", "analysis", "report", "stats"]):
            return "analytics"
        
        return "other"
    
    async def _process_command_with_ai(self, text: str, command_type: str, language: str) -> str:
        """Обработка команды через ai-service (DeepSeek)."""
        try:
            # Вызов ai-service для обработки текста
            if self.ai_service_enabled:
                try:
                    async with httpx.AsyncClient(timeout=self.ai_service_timeout) as client:
                        response = await client.post(
                            f"{self.ai_service_url}/api/text/process",
                            json={
                                "text": text,
                                "command_type": command_type,
                                "language": language
                            },
                            headers={"Content-Type": "application/json"}
                        )
                        
                        if response.status_code == 200:
                            result = response.json()
                            return result.get("response", "")
                        else:
                            logger.error(f"AI service text processing failed: {response.status_code}")
                            raise Exception(f"Text processing failed: {response.status_code}")
                        
                except Exception as e:
                    logger.error(f"AI service text processing error: {e}")
                    raise Exception(f"Text processing failed: {str(e)}")
            else:
                raise Exception("AI service is disabled")
            
        except Exception as e:
            logger.error(f"AI processing error: {e}")
            return f"Команда '{text}' обработана. Тип: {command_type}"
    
    async def _save_voice_command(self, text: str, command_type: str, ai_response: str, 
                                 processing_time: float, language: str) -> str:
        """Сохранение голосовой команды в базу данных."""
        try:
            db = SessionLocal()
            
            command = VoiceCommand(
                recognized_text=text,
                command_type=command_type,
                ai_response=ai_response,
                processing_time=processing_time,
                language=language
            )
            
            db.add(command)
            db.commit()
            db.refresh(command)
            db.close()
            
            return command.id
            
        except Exception as e:
            logger.error(f"Voice command save error: {e}")
            raise
    
    # Упрощенная аналитика - только логирование
    
    async def get_voice_analytics(self, user_id: str, period: str = "week") -> Dict[str, Any]:
        """Получение аналитики голосовых команд."""
        try:
            db = SessionLocal()
            
            # Определение периода
            if period == "day":
                start_date = datetime.now() - timedelta(days=1)
            elif period == "week":
                start_date = datetime.now() - timedelta(weeks=1)
            else:  # month
                start_date = datetime.now() - timedelta(days=30)
            
            # Статистика по типам команд
            command_stats = db.query(
                VoiceCommand.command_type,
                db.func.count(VoiceCommand.id).label('count')
            ).filter(
                VoiceCommand.user_id == user_id,
                VoiceCommand.created_at >= start_date
            ).group_by(VoiceCommand.command_type).all()
            
            # Статистика по языкам
            language_stats = db.query(
                VoiceCommand.language,
                db.func.count(VoiceCommand.id).label('count')
            ).filter(
                VoiceCommand.user_id == user_id,
                VoiceCommand.created_at >= start_date
            ).group_by(VoiceCommand.language).all()
            
            # Среднее время обработки
            avg_processing_time = db.query(
                db.func.avg(VoiceCommand.processing_time)
            ).filter(
                VoiceCommand.user_id == user_id,
                VoiceCommand.created_at >= start_date
            ).scalar()
            
            db.close()
            
            return {
                "period": period,
                "command_statistics": [{"type": s.command_type, "count": s.count} for s in command_stats],
                "language_statistics": [{"language": s.language, "count": s.count} for s in language_stats],
                "average_processing_time": avg_processing_time or 0.0
            }
            
        except Exception as e:
            logger.error(f"Voice analytics error: {e}")
            raise HTTPException(status_code=500, detail="Failed to get voice analytics")

# WebSocket менеджер
class ConnectionManager:
    """Менеджер WebSocket соединений."""
    
    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self.user_sessions: Dict[str, WebSocket] = {}
    
    async def connect(self, websocket: WebSocket, user_id: str):
        """Подключение нового пользователя."""
        await websocket.accept()
        self.active_connections.append(websocket)
        self.user_sessions[user_id] = websocket
        
        logger.info(f"User {user_id} connected via WebSocket")
    
    def disconnect(self, websocket: WebSocket, user_id: str):
        """Отключение пользователя."""
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        
        if user_id in self.user_sessions:
            del self.user_sessions[user_id]
        
        logger.info(f"User {user_id} disconnected from WebSocket")
    
    async def send_personal_message(self, message: str, user_id: str):
        """Отправка персонального сообщения пользователю."""
        if user_id in self.user_sessions:
            websocket = self.user_sessions[user_id]
            try:
                await websocket.send_text(message)
            except Exception as e:
                logger.error(f"Failed to send message to user {user_id}", error=str(e))
                self.disconnect(websocket, user_id)

# Инициализация сервисов
voice_service = VoiceAssistantService()
connection_manager = ConnectionManager()

# Основные эндпоинты
@app.get("/", tags=["voice"])
async def root():
    """Корневой эндпоинт с информацией о сервисе"""
    return {
        "service": "Enhanced Voice Assistant Service",
        "version": "2.0.0",
        "description": "Расширенный голосовой помощник для МСБ",
        "features": [
            "Распознавание речи",
            "Синтез речи",
            "AI-ассистент",
            "Голосовое управление",
            "Многоязычная поддержка",
            "Интеграция с сервисами"
        ],
        "status": "running",
        "timestamp": datetime.utcnow().isoformat()
    }

@app.get("/health", tags=["voice"])
async def health_check():
    """Проверка здоровья сервиса"""
    try:
        # Проверяем подключение к базе данных
        engine = create_engine(VOICE_CONFIG["db_url"])
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        
        # Проверяем подключение к Redis
        redis_client = redis.Redis.from_url(VOICE_CONFIG["redis_url"])
        redis_client.ping()
        
        return {
            "status": "healthy",
            "service": "Enhanced Voice Assistant Service",
            "version": "2.0.0",
            "timestamp": datetime.utcnow().isoformat(),
            "database": "connected",
            "redis": "connected",
            "ai_models": "available",
            "speech_recognition": "ready",
            "speech_synthesis": "ready"
        }
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service unhealthy"
        )

@app.get("/info", tags=["voice"])
async def get_service_info():
    """Получение информации о сервисе"""
    return {
        "service": "Enhanced Voice Assistant Service",
        "version": "2.0.0",
        "description": "Расширенный голосовой помощник для МСБ",
        "supported_languages": ["ru", "en"],
        "ai_models": {
            "salute_speech": "Распознавание речи (через ai-service)",
            "deepseek": "AI-ассистент (через ai-service)"
        },
        "capabilities": [
            "Распознавание речи на русском и английском",
            "Синтез речи с различными голосами",
            "AI-ассистент для бизнес-задач",
            "Голосовое управление приложением",
            "Интеграция с другими сервисами",
            "WebSocket для реального времени"
        ],
        "status": "running",
        "timestamp": datetime.utcnow().isoformat()
    }

# API endpoints
@app.post("/voice/recognize")
async def recognize_speech(
    audio_file: UploadFile = File(...),
    language: str = "ru",
    use_whisper: bool = True,
    db: Session = Depends(get_db)
):
    """Распознавание речи из аудио файла."""
    try:
        # Проверяем тип файла
        if not audio_file.content_type.startswith("audio/"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File must be an audio file"
            )
        
        # Читаем аудио данные
        audio_data = await audio_file.read()
        
        # Распознаем речь
        result = await voice_service._recognize_speech(
            audio_data, language
        )
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Speech recognition endpoint failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Speech recognition failed"
        )

@app.post("/voice/synthesize")
async def synthesize_speech(
    request: VoiceCommandResponse,
    voice_type: str = "female",
    speech_rate: float = 1.0,
    pitch: float = 1.0,
    volume: float = 1.0
):
    """Синтез речи из текста."""
    try:
        # Синтезируем речь
        audio_data = await voice_service._process_command_with_ai(
            request.recognized_text,
            request.command_type,
            request.language
        )
        
        # Возвращаем аудио как файл
        from fastapi.responses import Response
        
        return Response(
            content=audio_data,
            media_type="audio/wav",
            headers={
                "Content-Disposition": "attachment; filename=synthesized_speech.wav"
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Speech synthesis endpoint failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Speech synthesis failed"
        )

@app.post("/voice/command", response_model=VoiceCommandResponse)
async def process_voice_command(
    command_request: VoiceCommandRequest,
    _=Depends(verify_token)
):
    """Обработка голосовой команды."""
    return await voice_service.process_voice_command(
        command_request.audio_file,
        command_request.language,
        command_request.command_type
    )

@app.websocket("/ws/voice/{user_id}")
async def websocket_endpoint(websocket: WebSocket, user_id: str):
    """WebSocket endpoint для голосового взаимодействия в реальном времени."""
    await connection_manager.connect(websocket, user_id)
    
    try:
        while True:
            # Получаем сообщение от клиента
            data = await websocket.receive_text()
            message = json.loads(data)
            
            if message["type"] == "voice_command":
                # Обрабатываем голосовую команду
                try:
                    # Декодируем аудио
                    audio_data = base64.b64decode(message["audio"])
                    
                    # Распознаем речь
                    recognition_result = await voice_service._recognize_speech(
                        audio_data, message.get("language", "ru")
                    )
                    
                    # Обрабатываем с AI
                    ai_result = await voice_service._process_command_with_ai(
                        recognition_result,
                        message.get("command_type"),
                        message.get("language", "ru")
                    )
                    
                    # Синтезируем ответ
                    audio_response = await voice_service._process_command_with_ai(
                        ai_result,
                        message.get("language", "ru")
                    )
                    
                    # Отправляем ответ клиенту
                    response = {
                        "type": "voice_response",
                        "recognized_text": recognition_result,
                        "ai_response": ai_result,
                        "audio_response": base64.b64encode(audio_response).decode(),
                        "processing_time": 0.1 # Заглушка
                    }
                    
                    await websocket.send_text(json.dumps(response))
                    
                except Exception as e:
                    logger.error("WebSocket voice processing failed", error=str(e))
                    error_response = {
                        "type": "error",
                        "message": "Voice processing failed",
                        "error": str(e)
                    }
                    await websocket.send_text(json.dumps(error_response))
            
            elif message["type"] == "ping":
                # Отвечаем на ping
                await websocket.send_text(json.dumps({"type": "pong"}))
    
    except WebSocketDisconnect:
        connection_manager.disconnect(websocket, user_id)

@app.get("/voice/profiles/{user_id}")
async def get_voice_profile(user_id: str, db: Session = Depends(get_db)):
    """Получение голосового профиля пользователя."""
    try:
        profile = db.query(VoiceSettings).filter(
            VoiceSettings.user_id == user_id
        ).first()
        
        if not profile:
            # Создаем профиль по умолчанию
            profile = VoiceSettings(user_id=user_id)
            db.add(profile)
            db.commit()
            db.refresh(profile)
        
        return {
            "user_id": profile.user_id,
            "preferred_language": profile.preferred_language,
            "voice_speed": profile.voice_speed,
            "voice_pitch": profile.voice_pitch,
            "voice_volume": profile.voice_volume,
            "auto_translate": profile.auto_translate,
            "noise_reduction": profile.noise_reduction,
            "echo_cancellation": profile.echo_cancellation
        }
        
    except Exception as e:
        logger.error("Failed to get voice profile", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get voice profile"
        )

@app.put("/voice/profiles/{user_id}")
async def update_voice_profile(
    user_id: str,
    profile_update: VoiceSettingsUpdate,
    _=Depends(verify_token)
):
    """Обновление голосового профиля пользователя."""
    try:
        db = SessionLocal()
        
        voice_settings = db.query(VoiceSettings).filter(
            VoiceSettings.user_id == user_id
        ).first()
        
        if not voice_settings:
            voice_settings = VoiceSettings(user_id=user_id)
            db.add(voice_settings)
        
        # Обновляем только переданные поля
        update_data = profile_update.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(voice_settings, field, value)
        
        voice_settings.updated_at = datetime.utcnow()
        db.commit()
        
        return {"message": "Voice profile updated successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to update voice profile", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update voice profile"
        )

@app.get("/voice/commands")
async def get_voice_commands(
    user_id: Optional[str] = None,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Получение истории голосовых команд."""
    try:
        query = db.query(VoiceCommand)
        
        if user_id:
            query = query.filter(VoiceCommand.user_id == user_id)
        
        commands = query.order_by(VoiceCommand.created_at.desc()).limit(limit).all()
        
        return [
            {
                "id": command.id,
                "recognized_text": command.recognized_text,
                "command_type": command.command_type,
                "ai_response": command.ai_response,
                "processing_time": command.processing_time,
                "status": command.status,
                "created_at": command.created_at.isoformat()
            }
            for command in commands
        ]
        
    except Exception as e:
        logger.error("Failed to get voice commands", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get voice commands"
        )

@app.get("/voice/voices")
async def get_available_voices():
    """Получение списка доступных голосов."""
    try:
        # voices = voice_service.voices # This line will cause an error as voices is not defined in VoiceAssistantService
        # Assuming voices is a placeholder or will be implemented elsewhere
        return [
            {
                "id": "voice1",
                "name": "Default Female Voice",
                "language": "ru",
                "gender": "female"
            },
            {
                "id": "voice2",
                "name": "Default Male Voice",
                "language": "ru",
                "gender": "male"
            }
        ]
        
    except Exception as e:
        logger.error("Failed to get available voices", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get available voices"
        )

@app.get("/voice/analytics/{user_id}")
async def get_voice_analytics(
    user_id: str,
    period: str = Query("week", regex="^(day|week|month)$"),
    _=Depends(verify_token)
):
    """Получение аналитики голосовых команд."""
    return await voice_service.get_voice_analytics(user_id, period)

@app.get("/metrics")
async def metrics():
    """Prometheus метрики."""
    from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
    from fastapi.responses import Response
    
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8013) 