"""
Единая конфигурация логирования для всех сервисов MSB Platform
"""

import logging
import json
import sys
from datetime import datetime
from typing import Any, Dict, Optional
import structlog
from pythonjsonlogger import jsonlogger


class StructuredFormatter(jsonlogger.JsonFormatter):
    """Кастомный форматтер для структурированного логирования."""
    
    def add_fields(self, log_record: Dict[str, Any], record: logging.LogRecord, message_dict: Dict[str, Any]) -> None:
        super().add_fields(log_record, record, message_dict)
        
        # Добавляем стандартные поля
        log_record['timestamp'] = datetime.utcnow().isoformat()
        log_record['level'] = record.levelname
        log_record['logger'] = record.name
        log_record['service'] = getattr(record, 'service', 'unknown')
        log_record['request_id'] = getattr(record, 'request_id', None)
        log_record['user_id'] = getattr(record, 'user_id', None)
        log_record['correlation_id'] = getattr(record, 'correlation_id', None)
        
        # Добавляем контекстные поля
        if hasattr(record, 'extra_fields'):
            log_record.update(record.extra_fields)


class ServiceLogger:
    """Базовый класс для логирования сервисов."""
    
    def __init__(self, service_name: str, log_level: str = "INFO"):
        self.service_name = service_name
        self.log_level = log_level
        self.logger = self._setup_logger()
    
    def _setup_logger(self) -> logging.Logger:
        """Настройка логгера для сервиса."""
        logger = logging.getLogger(self.service_name)
        logger.setLevel(getattr(logging, self.log_level.upper()))
        
        # Удаляем существующие обработчики
        logger.handlers.clear()
        
        # Консольный обработчик с JSON форматированием
        console_handler = logging.StreamHandler(sys.stdout)
        formatter = StructuredFormatter(
            '%(timestamp)s %(level)s %(logger)s %(service)s %(message)s'
        )
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)
        
        # Файловый обработчик (опционально)
        file_handler = logging.FileHandler(f'/var/log/{self.service_name}.log')
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
        
        return logger
    
    def log(self, level: str, message: str, **kwargs) -> None:
        """Основной метод логирования."""
        extra_fields = {
            'service': self.service_name,
            **kwargs
        }
        
        # Создаем запись лога
        record = logging.LogRecord(
            name=self.logger.name,
            level=getattr(logging, level.upper()),
            pathname='',
            lineno=0,
            msg=message,
            args=(),
            exc_info=None
        )
        
        # Добавляем дополнительные поля
        record.extra_fields = extra_fields
        
        # Логируем
        self.logger.handle(record)
    
    def info(self, message: str, **kwargs) -> None:
        """Логирование информационных сообщений."""
        self.log('INFO', message, **kwargs)
    
    def warning(self, message: str, **kwargs) -> None:
        """Логирование предупреждений."""
        self.log('WARNING', message, **kwargs)
    
    def error(self, message: str, **kwargs) -> None:
        """Логирование ошибок."""
        self.log('ERROR', message, **kwargs)
    
    def debug(self, message: str, **kwargs) -> None:
        """Логирование отладочной информации."""
        self.log('DEBUG', message, **kwargs)
    
    def critical(self, message: str, **kwargs) -> None:
        """Логирование критических ошибок."""
        self.log('CRITICAL', message, **kwargs)


def setup_structlog(service_name: str, log_level: str = "INFO") -> structlog.BoundLogger:
    """Настройка structlog для сервиса."""
    
    # Конфигурация процессоров
    processors = [
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.add_log_level,
        structlog.processors.merge_dicts,
        structlog.processors.CallsiteParameterAdder(
            parameters=[
                structlog.processors.CallsiteParameter.FILENAME,
                structlog.processors.CallsiteParameter.FUNC_NAME,
                structlog.processors.CallsiteParameter.LINENO,
            ]
        ),
        structlog.processors.dict_tracebacks,
        structlog.processors.JSONRenderer()
    ]
    
    # Настройка structlog
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )
    
    # Создание логгера
    logger = structlog.get_logger(service_name)
    
    # Добавляем контекст сервиса
    logger = logger.bind(service=service_name)
    
    return logger


class RequestLogger:
    """Логгер для HTTP запросов."""
    
    def __init__(self, service_name: str):
        self.service_name = service_name
        self.logger = setup_structlog(service_name)
    
    def log_request(self, method: str, path: str, status_code: int, 
                   duration: float, user_id: Optional[str] = None,
                   request_id: Optional[str] = None, **kwargs) -> None:
        """Логирование HTTP запроса."""
        self.logger.info(
            "HTTP request processed",
            method=method,
            path=path,
            status_code=status_code,
            duration_ms=duration * 1000,
            user_id=user_id,
            request_id=request_id,
            **kwargs
        )
    
    def log_error(self, error: Exception, request_id: Optional[str] = None,
                 user_id: Optional[str] = None, **kwargs) -> None:
        """Логирование ошибок."""
        self.logger.error(
            "Request error",
            error=str(error),
            error_type=type(error).__name__,
            request_id=request_id,
            user_id=user_id,
            **kwargs
        )


class DatabaseLogger:
    """Логгер для операций с базой данных."""
    
    def __init__(self, service_name: str):
        self.service_name = service_name
        self.logger = setup_structlog(service_name)
    
    def log_query(self, query: str, duration: float, rows_affected: int = 0,
                 **kwargs) -> None:
        """Логирование SQL запросов."""
        self.logger.debug(
            "Database query executed",
            query=query[:200] + "..." if len(query) > 200 else query,
            duration_ms=duration * 1000,
            rows_affected=rows_affected,
            **kwargs
        )
    
    def log_connection(self, action: str, **kwargs) -> None:
        """Логирование подключений к БД."""
        self.logger.info(
            f"Database connection {action}",
            **kwargs
        )


class BusinessLogger:
    """Логгер для бизнес-логики."""
    
    def __init__(self, service_name: str):
        self.service_name = service_name
        self.logger = setup_structlog(service_name)
    
    def log_business_event(self, event_type: str, user_id: str, 
                          data: Dict[str, Any], **kwargs) -> None:
        """Логирование бизнес-событий."""
        self.logger.info(
            "Business event",
            event_type=event_type,
            user_id=user_id,
            event_data=data,
            **kwargs
        )
    
    def log_user_action(self, action: str, user_id: str, 
                       resource: str, **kwargs) -> None:
        """Логирование действий пользователя."""
        self.logger.info(
            "User action",
            action=action,
            user_id=user_id,
            resource=resource,
            **kwargs
        )


# Глобальные логгеры для разных типов событий
def get_service_logger(service_name: str) -> structlog.BoundLogger:
    """Получение логгера сервиса."""
    return setup_structlog(service_name)


def get_request_logger(service_name: str) -> RequestLogger:
    """Получение логгера для HTTP запросов."""
    return RequestLogger(service_name)


def get_database_logger(service_name: str) -> DatabaseLogger:
    """Получение логгера для операций с БД."""
    return DatabaseLogger(service_name)


def get_business_logger(service_name: str) -> BusinessLogger:
    """Получение логгера для бизнес-логики."""
    return BusinessLogger(service_name)

