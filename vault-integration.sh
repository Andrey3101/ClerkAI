#!/bin/bash

# Скрипт интеграции Vault с сервисами MSB Platform
set -e

# Цвета для вывода
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Проверка наличия Vault токена
check_vault_token() {
    if [ ! -f "vault-token.txt" ]; then
        log_error "Файл vault-token.txt не найден. Сначала запустите init-vault.sh"
        exit 1
    fi
    
    VAULT_TOKEN=$(cat vault-token.txt)
    export VAULT_TOKEN
    export VAULT_ADDR=http://localhost:8200
}

# Обновление Docker Compose для использования Vault
update_docker_compose() {
    log_info "Обновление Docker Compose для интеграции с Vault..."
    
    # Создаем новый docker-compose.yml с Vault интеграцией
    cat > docker-compose.vault.yml << 'EOF'
version: '3.8'

services:
  # Vault для управления секретами
  vault:
    image: vault:1.15
    ports:
      - "8200:8200"
    volumes:
      - ./vault-config.hcl:/vault/config/vault.hcl:ro
      - vault-data:/vault/data
    environment:
      - VAULT_ADDR=http://0.0.0.0:8200
    cap_add:
      - IPC_LOCK
    networks:
      - production-network
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 512M
          cpus: '0.5'
        reservations:
          memory: 256M
          cpus: '0.25'

  # API Gateway с Vault интеграцией
  api-gateway:
    build: ./api-gateway
    ports:
      - "8000:8000"
    environment:
      - NODE_ENV=production
      - VAULT_ADDR=http://vault:8200
      - VAULT_TOKEN=${VAULT_API_GATEWAY_TOKEN}
      - REDIS_URL=redis://redis-node-1:6379/0
    depends_on:
      - vault
      - redis-node-1
    networks:
      - production-network
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 512M
          cpus: '0.5'
        reservations:
          memory: 256M
          cpus: '0.25'

  # Auth Service с Vault интеграцией
  auth-service:
    build: ./auth-service
    ports:
      - "8001:8001"
    environment:
      - NODE_ENV=production
      - VAULT_ADDR=http://vault:8200
      - VAULT_TOKEN=${VAULT_SERVICES_TOKEN}
      - DB_URL=postgresql://msb_user:${POSTGRES_PASSWORD}@postgres:5432/msb_platform
      - RABBITMQ_URL=amqp://guest:${RABBITMQ_PASSWORD}@rabbitmq:5672/
      - REDIS_URL=redis://redis-node-1:6379/0
    depends_on:
      - vault
      - postgres
      - rabbitmq
      - redis-node-1
    networks:
      - production-network
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 1G
          cpus: '1.0'
        reservations:
          memory: 512M
          cpus: '0.5'

  # AI Service с Vault интеграцией
  ai-service:
    build: ./ai-service
    ports:
      - "8002:8002"
    environment:
      - NODE_ENV=production
      - VAULT_ADDR=http://vault:8200
      - VAULT_TOKEN=${VAULT_SERVICES_TOKEN}
      - DB_URL=postgresql://msb_user:${POSTGRES_PASSWORD}@postgres:5432/msb_platform
      - REDIS_URL=redis://redis-node-1:6379/0
      - RABBITMQ_URL=amqp://guest:${RABBITMQ_PASSWORD}@rabbitmq:5672/
    depends_on:
      - vault
      - postgres
      - redis-node-1
      - rabbitmq
    networks:
      - production-network
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 2G
          cpus: '2.0'
        reservations:
          memory: 1G
          cpus: '1.0'

  # Documents Service с Vault интеграцией
  documents-service:
    build: ./documents-service
    ports:
      - "8003:8003"
    environment:
      - NODE_ENV=production
      - VAULT_ADDR=http://vault:8200
      - VAULT_TOKEN=${VAULT_SERVICES_TOKEN}
      - DB_URL=postgresql://msb_user:${POSTGRES_PASSWORD}@postgres:5432/msb_platform
      - REDIS_URL=redis://redis-node-1:6379/0
      - RABBITMQ_URL=amqp://guest:${RABBITMQ_PASSWORD}@rabbitmq:5672/
    depends_on:
      - vault
      - postgres
      - redis-node-1
      - rabbitmq
    networks:
      - production-network
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 1G
          cpus: '1.0'
        reservations:
          memory: 512M
          cpus: '0.5'

  # Voice Assistant с Vault интеграцией
  voice-assistant:
    build: ./voice-assistant
    ports:
      - "8005:8005"
    environment:
      - NODE_ENV=production
      - VAULT_ADDR=http://vault:8200
      - VAULT_TOKEN=${VAULT_SERVICES_TOKEN}
      - DB_URL=postgresql://msb_user:${POSTGRES_PASSWORD}@postgres:5432/msb_platform
      - REDIS_URL=redis://redis-node-1:6379/0
      - RABBITMQ_URL=amqp://guest:${RABBITMQ_PASSWORD}@rabbitmq:5672/
    depends_on:
      - vault
      - postgres
      - redis-node-1
      - rabbitmq
    networks:
      - production-network
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 2G
          cpus: '2.0'
        reservations:
          memory: 1G
          cpus: '1.0'

  # Task Service с Vault интеграцией
  task-service:
    build: ./task-service
    ports:
      - "8009:8009"
    environment:
      - NODE_ENV=production
      - VAULT_ADDR=http://vault:8200
      - VAULT_TOKEN=${VAULT_SERVICES_TOKEN}
      - DB_URL=postgresql://msb_user:${POSTGRES_PASSWORD}@postgres:5432/msb_platform
      - REDIS_URL=redis://redis-node-1:6379/0
      - RABBITMQ_URL=amqp://guest:${RABBITMQ_PASSWORD}@rabbitmq:5672/
    depends_on:
      - vault
      - postgres
      - redis-node-1
      - rabbitmq
    networks:
      - production-network
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 1G
          cpus: '1.0'
        reservations:
          memory: 512M
          cpus: '0.5'

  # Консолидированная база данных PostgreSQL
  postgres:
    image: postgres:15-alpine
    ports:
      - "5432:5432"
    environment:
      - POSTGRES_DB=msb_platform
      - POSTGRES_USER=msb_user
      - POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
    volumes:
      - postgres-data:/var/lib/postgresql/data
      - ./database_migration.sql:/docker-entrypoint-initdb.d/01-init.sql:ro
    networks:
      - production-network
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 2G
          cpus: '2.0'
        reservations:
          memory: 1G
          cpus: '1.0'
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U msb_user -d msb_platform"]
      interval: 30s
      timeout: 10s
      retries: 3

  # Redis кластер (3 узла)
  redis-node-1:
    image: redis:7-alpine
    command: redis-server --appendonly yes --cluster-enabled yes --cluster-config-file nodes.conf --cluster-node-timeout 5000 --port 6379
    ports:
      - "6379:6379"
    volumes:
      - redis-node-1-data:/data
    networks:
      - production-network
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 512M
          cpus: '0.5'
        reservations:
          memory: 256M
          cpus: '0.25'

  redis-node-2:
    image: redis:7-alpine
    command: redis-server --appendonly yes --cluster-enabled yes --cluster-config-file nodes.conf --cluster-node-timeout 5000 --port 6379
    ports:
      - "6380:6379"
    volumes:
      - redis-node-2-data:/data
    networks:
      - production-network
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 512M
          cpus: '0.5'
        reservations:
          memory: 256M
          cpus: '0.25'

  redis-node-3:
    image: redis:7-alpine
    command: redis-server --appendonly yes --cluster-enabled yes --cluster-config-file nodes.conf --cluster-node-timeout 5000 --port 6379
    ports:
      - "6381:6379"
    volumes:
      - redis-node-3-data:/data
    networks:
      - production-network
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 512M
          cpus: '0.5'
        reservations:
          memory: 256M
          cpus: '0.25'

  # RabbitMQ
  rabbitmq:
    image: rabbitmq:3-management-alpine
    ports:
      - "5672:5672"
      - "15672:15672"
    environment:
      - RABBITMQ_DEFAULT_USER=guest
      - RABBITMQ_DEFAULT_PASS=${RABBITMQ_PASSWORD}
    volumes:
      - rabbitmq-data:/var/lib/rabbitmq
    networks:
      - production-network
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 512M
          cpus: '0.5'
        reservations:
          memory: 256M
          cpus: '0.25'

  # ELK Stack
  elasticsearch:
    image: docker.elastic.co/elasticsearch/elasticsearch:8.8.0
    environment:
      - discovery.type=single-node
      - xpack.security.enabled=false
      - "ES_JAVA_OPTS=-Xms512m -Xmx512m"
    volumes:
      - elasticsearch-data:/usr/share/elasticsearch/data
    networks:
      - production-network
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 1G
          cpus: '1.0'
        reservations:
          memory: 512M
          cpus: '0.5'

  logstash:
    image: docker.elastic.co/logstash/logstash:8.8.0
    volumes:
      - ./logstash/config/logstash.yml:/usr/share/logstash/config/logstash.yml:ro
      - ./logstash/pipeline:/usr/share/logstash/pipeline:ro
    networks:
      - production-network
    restart: unless-stopped
    depends_on:
      - elasticsearch
    deploy:
      resources:
        limits:
          memory: 512M
          cpus: '0.5'
        reservations:
          memory: 256M
          cpus: '0.25'

  kibana:
    image: docker.elastic.co/kibana/kibana:8.8.0
    ports:
      - "5601:5601"
    environment:
      - ELASTICSEARCH_HOSTS=http://elasticsearch:9200
    networks:
      - production-network
    restart: unless-stopped
    depends_on:
      - elasticsearch
    deploy:
      resources:
        limits:
          memory: 512M
          cpus: '0.5'
        reservations:
          memory: 256M
          cpus: '0.25'

  # Prometheus + Grafana
  prometheus:
    image: prom/prometheus:latest
    ports:
      - "9090:9090"
    volumes:
      - ./monitoring/prometheus.yml:/etc/prometheus/prometheus.yml:ro
      - prometheus-data:/prometheus
    networks:
      - production-network
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 512M
          cpus: '0.5'
        reservations:
          memory: 256M
          cpus: '0.25'

  grafana:
    image: grafana/grafana:latest
    ports:
      - "3000:3000"
    environment:
      - GF_SECURITY_ADMIN_PASSWORD=${GRAFANA_PASSWORD}
    volumes:
      - grafana-data:/var/lib/grafana
    networks:
      - production-network
    restart: unless-stopped
    depends_on:
      - prometheus
    deploy:
      resources:
        limits:
          memory: 512M
          cpus: '0.5'
        reservations:
          memory: 256M
          cpus: '0.25'

volumes:
  vault-data:
  postgres-data:
  redis-node-1-data:
  redis-node-2-data:
  redis-node-3-data:
  rabbitmq-data:
  elasticsearch-data:
  prometheus-data:
  grafana-data:

networks:
  production-network:
    driver: bridge
EOF

    log_success "Docker Compose обновлен для интеграции с Vault"
}

# Создание .env файла с переменными окружения
create_env_file() {
    log_info "Создание .env файла с переменными окружения..."
    
    cat > .env << 'EOF'
# Vault токены (заполняются автоматически)
VAULT_API_GATEWAY_TOKEN=
VAULT_SERVICES_TOKEN=

# База данных (пароли генерируются Vault)
POSTGRES_PASSWORD=
RABBITMQ_PASSWORD=

# Grafana
GRAFANA_PASSWORD=

# Домены (заполните своими значениями)
DOMAIN=msb-platform.ru
API_DOMAIN=api.msb-platform.ru
FRONTEND_DOMAIN=msb-platform.ru

# SSL сертификаты
SSL_EMAIL=admin@msb-platform.ru
SSL_STAGING=false

# Мониторинг
PROMETHEUS_RETENTION_DAYS=30
GRAFANA_RETENTION_DAYS=90

# Логирование
LOG_LEVEL=INFO
EOF

    log_success ".env файл создан"
}

# Обновление конфигураций сервисов для работы с Vault
update_service_configs() {
    log_info "Обновление конфигураций сервисов..."
    
    # API Gateway
    cat > api-gateway/vault_config.py << 'EOF'
import os
import hvac
import logging

logger = logging.getLogger(__name__)

class VaultConfig:
    def __init__(self):
        self.client = hvac.Client(
            url=os.getenv('VAULT_ADDR', 'http://localhost:8200'),
            token=os.getenv('VAULT_TOKEN')
        )
    
    def get_secret(self, path):
        """Получение секрета из Vault"""
        try:
            response = self.client.secrets.kv.v2.read_secret_version(path=path)
            return response['data']['data']
        except Exception as e:
            logger.error(f"Ошибка получения секрета {path}: {e}")
            return None
    
    def get_jwt_secret(self):
        """Получение JWT секрета"""
        secrets = self.get_secret('msb/jwt')
        return secrets.get('jwt_secret') if secrets else None
    
    def get_database_secrets(self):
        """Получение секретов базы данных"""
        return self.get_secret('msb/database')
    
    def get_api_secrets(self):
        """Получение API секретов"""
        return self.get_secret('msb/api')
    
    def get_smtp_secrets(self):
        """Получение SMTP секретов"""
        return self.get_secret('msb/smtp')

# Глобальный экземпляр
vault_config = VaultConfig()
EOF

    # Auth Service
    cat > auth-service/vault_integration.py << 'EOF'
import os
import hvac
import logging

logger = logging.getLogger(__name__)

class VaultIntegration:
    def __init__(self):
        self.client = hvac.Client(
            url=os.getenv('VAULT_ADDR', 'http://localhost:8200'),
            token=os.getenv('VAULT_TOKEN')
        )
    
    def get_jwt_secret(self):
        """Получение JWT секрета из Vault"""
        try:
            response = self.client.secrets.kv.v2.read_secret_version(path='msb/jwt')
            return response['data']['data']['jwt_secret']
        except Exception as e:
            logger.error(f"Ошибка получения JWT секрета: {e}")
            return None
    
    def get_csrf_secret(self):
        """Получение CSRF секрета из Vault"""
        try:
            response = self.client.secrets.kv.v2.read_secret_version(path='msb/jwt')
            return response['data']['data'].get('csrf_secret')
        except Exception as e:
            logger.error(f"Ошибка получения CSRF секрета: {e}")
            return None

vault_integration = VaultIntegration()
EOF

    # AI Service
    cat > ai-service/vault_helper.py << 'EOF'
import os
import hvac
import logging

logger = logging.getLogger(__name__)

class VaultHelper:
    def __init__(self):
        self.client = hvac.Client(
            url=os.getenv('VAULT_ADDR', 'http://localhost:8200'),
            token=os.getenv('VAULT_TOKEN')
        )
    
    def get_api_keys(self):
        """Получение API ключей из Vault"""
        try:
            response = self.client.secrets.kv.v2.read_secret_version(path='msb/api')
            return response['data']['data']
        except Exception as e:
            logger.error(f"Ошибка получения API ключей: {e}")
            return {}
    
    def get_openai_key(self):
        """Получение OpenAI API ключа"""
        api_keys = self.get_api_keys()
        return api_keys.get('openai_api_key')
    
    def get_deepseek_key(self):
        """Получение DeepSeek API ключа"""
        api_keys = self.get_api_keys()
        return api_keys.get('deepseek_api_key')

vault_helper = VaultHelper()
EOF

    log_success "Конфигурации сервисов обновлены для работы с Vault"
}

# Создание requirements.txt для Vault клиентов
create_requirements() {
    log_info "Создание requirements.txt для Vault клиентов..."
    
    cat > requirements-vault.txt << 'EOF'
# Vault клиент для Python
hvac>=1.0.0

# Дополнительные зависимости для безопасности
cryptography>=3.4.8
pyjwt>=2.3.0
passlib>=1.7.4
bcrypt>=3.2.0
EOF

    log_success "requirements-vault.txt создан"
}

# Основная функция
main() {
    log_info "Начинаем интеграцию Vault с сервисами..."
    
    check_vault_token
    update_docker_compose
    create_env_file
    update_service_configs
    create_requirements
    
    log_success "Интеграция Vault завершена!"
    log_info "Следующие шаги:"
    log_info "1. Заполните .env файл реальными значениями"
    log_info "2. Установите зависимости: pip install -r requirements-vault.txt"
    log_info "3. Запустите: docker-compose -f docker-compose.vault.yml up -d"
}

main "$@" 