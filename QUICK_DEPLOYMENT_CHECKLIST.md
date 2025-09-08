# Шпаргалка быстрого развертывания MSB Platform

## 🚀 Быстрый старт (5 минут)

### 1. Подготовка сервера
```bash
# Подключение
ssh root@your-server-ip

# Обновление и установка зависимостей
apt update && apt upgrade -y
apt install -y docker.io docker-compose nginx certbot python3-certbot-nginx jq openssl curl

# Настройка Docker
systemctl enable docker && systemctl start docker
usermod -aG docker $USER
```

### 2. Клонирование проекта
```bash
mkdir -p /opt/msb-platform && cd /opt/msb-platform
git clone https://github.com/your-username/msb-platform.git .
chmod +x *.sh
```

### 3. Исправление безопасности
```bash
# Автоматическое исправление всех проблем
./fix-security-issues.sh

# Замена секретов (КРИТИЧНО!)
cat SECRETS_REPLACEMENT_GUIDE.md
# Замените все секреты на реальные значения
```

### 4. Развертывание
```bash
# Запуск сервисов
docker-compose -f docker-compose.vault.yml up -d

# Настройка домена и SSL
# Добавьте A запись: api.msb-platform.ru -> ваш-ip
certbot --nginx -d api.msb-platform.ru -d msb-platform.ru
```

## 📋 Пошаговый чек-лист

### ✅ Подготовка сервера
- [ ] Установлен Ubuntu 22.04 LTS
- [ ] Установлены Docker и Docker Compose
- [ ] Установлен Nginx и Certbot
- [ ] Настроен файрвол (UFW)
- [ ] Настроено доменное имя

### ✅ Безопасность
- [ ] Запущен `fix-security-issues.sh`
- [ ] Заменены все секреты на реальные значения
- [ ] Настроен Vault
- [ ] Исправлены CORS настройки
- [ ] Добавлен rate limiting

### ✅ Развертывание
- [ ] Запущены все сервисы
- [ ] Настроен Nginx
- [ ] Получены SSL сертификаты
- [ ] Настроен мониторинг
- [ ] Настроены бэкапы

### ✅ Тестирование
- [ ] Проверено здоровье сервисов
- [ ] Протестирован CORS
- [ ] Протестирован rate limiting
- [ ] Протестирован Vault
- [ ] Проверены SSL сертификаты

## 🔧 Команды для мониторинга

### Проверка статуса
```bash
# Статус сервисов
docker-compose -f docker-compose.vault.yml ps

# Логи сервисов
docker-compose -f docker-compose.vault.yml logs

# Мониторинг ресурсов
htop
df -h
free -h
```

### Проверка безопасности
```bash
# Проверка Vault
curl http://localhost:8200/v1/sys/health

# Проверка CORS
curl -X OPTIONS -H "Origin: https://msb-platform.ru" https://api.msb-platform.ru/api/auth/login

# Проверка rate limiting
for i in {1..110}; do curl https://api.msb-platform.ru/api/auth/health; done
```

## 🚨 Критические моменты

### НЕ ЗАБУДЬТЕ:
1. **Заменить секреты** на реальные значения
2. **Сохранить ключи Vault** в безопасном месте
3. **Настроить доменное имя** перед получением SSL
4. **Протестировать** все функции
5. **Настроить бэкапы**

### ПРОБЛЕМЫ:
- **Vault не запускается**: Проверьте Docker и порт 8200
- **CORS ошибки**: Примените исправления из `CORS_FIX_INSTRUCTIONS.md`
- **Rate limiting не работает**: Проверьте Redis и Nginx конфигурацию
- **SSL ошибки**: Проверьте доменное имя и DNS записи

## 📞 Быстрая помощь

### Логи и отладка:
```bash
# Просмотр всех логов
docker-compose -f docker-compose.vault.yml logs -f

# Проверка конкретного сервиса
docker-compose -f docker-compose.vault.yml logs api-gateway

# Проверка конфигурации Nginx
nginx -t
```

### Перезапуск сервисов:
```bash
# Перезапуск всех сервисов
docker-compose -f docker-compose.vault.yml restart

# Перезапуск конкретного сервиса
docker-compose -f docker-compose.vault.yml restart api-gateway
```

### Восстановление:
```bash
# Восстановление из бэкапа
cp -r /opt/msb-platform-backup-YYYYMMDD /opt/msb-platform

# Перезапуск Vault
docker-compose -f docker-compose.vault.yml restart vault
```

## 🎯 Результат

После выполнения всех шагов у вас будет:
- ✅ Безопасный MSB Platform в облаке
- ✅ Настроенный Vault для управления секретами
- ✅ Исправленные CORS настройки
- ✅ Работающий rate limiting
- ✅ SSL сертификаты
- ✅ Мониторинг и бэкапы

**MSB Platform готов к использованию!** 🚀

---
*Шпаргалка создана: $(date)* 