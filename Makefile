# SedAlert-AB · Makefile
# Uso: make <target>
# Requiere Docker Compose v2 y haber ejecutado make setup al menos una vez.

.DEFAULT_GOAL := help
.PHONY: help setup up down restart logs ps shell-postgres shell-redis reset backup lint

# Servicio opcional para logs/shell: make logs svc=postgres
svc ?=

help:
	@echo ""
	@echo "  SedAlert-AB · Comandos disponibles"
	@echo "  ───────────────────────────────────────────────────────────"
	@echo "  make setup          Bootstrap inicial (certs, hosts, buckets)"
	@echo "  make up             Levantar todos los servicios"
	@echo "  make down           Detener servicios (datos preservados)"
	@echo "  make restart        Reiniciar todos los servicios"
	@echo "  make logs [svc=X]   Ver logs (todos o de un servicio)"
	@echo "  make ps             Estado de contenedores"
	@echo "  make shell-postgres Consola psql interactiva"
	@echo "  make shell-redis    Consola redis-cli interactiva"
	@echo "  make backup         Backup de PostgreSQL"
	@echo "  make reset          Reset COMPLETO (borra todos los datos)"
	@echo "  ───────────────────────────────────────────────────────────"
	@echo ""

setup:
	@chmod +x scripts/*.sh
	@./scripts/setup.sh

up:
	docker compose up -d

down:
	docker compose down

restart:
	docker compose restart $(svc)

logs:
	@if [ -n "$(svc)" ]; then \
		docker compose logs -f $(svc); \
	else \
		docker compose logs -f; \
	fi

ps:
	docker compose ps

shell-postgres:
	@set -o allexport; source .env; set +o allexport; \
	docker compose exec postgres psql -U $$POSTGRES_USER -d $$POSTGRES_DB

shell-redis:
	@set -o allexport; source .env; set +o allexport; \
	docker compose exec redis redis-cli -a $$REDIS_PASSWORD

backup:
	@chmod +x scripts/backup-postgres.sh
	@./scripts/backup-postgres.sh

reset:
	@chmod +x scripts/reset-environment.sh
	@./scripts/reset-environment.sh
