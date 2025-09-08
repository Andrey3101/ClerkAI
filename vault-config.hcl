storage "file" {
  path = "/vault/data"
}

listener "tcp" {
  address     = "0.0.0.0:8200"
  tls_disable = 1
}

api_addr = "http://0.0.0.0:8200"
cluster_addr = "https://0.0.0.0:8201"

ui = true

# Настройки безопасности
disable_mlock = true
log_level = "info"

# Настройки для продакшена
max_lease_ttl = "8760h"
default_lease_ttl = "24h" 