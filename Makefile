.PHONY: help install dev test coverage lint typecheck build run down logs \
        db-migrate db-reset sync-fred sync-akshare sync-yahoo sync-all \
        docker-up docker-down docker-logs docker-build

PYTHON ?= python3
# Shared venv with the sibling quant_trade-main project (already has yfinance + akshare)
VENV ?= /Users/chengming/home/quant_trade-main/venv
PIP = $(VENV)/bin/pip
PYTEST = $(VENV)/bin/pytest
UVICORN = $(VENV)/bin/uvicorn
CELERY = $(VENV)/bin/celery

help:
	@echo "Marco — Macro Intelligence Platform"
	@echo ""
	@echo "Setup:"
	@echo "  make install         - Install backend Python deps in venv"
	@echo "  make install-fe      - Install frontend deps"
	@echo ""
	@echo "Dev:"
	@echo "  make dev             - Run backend (uvicorn :8010)"
	@echo "  make dev-fe          - Run frontend (vite :5180)"
	@echo "  make worker          - Run Celery worker"
	@echo "  make beat            - Run Celery beat scheduler"
	@echo ""
	@echo "Quality:"
	@echo "  make test            - Run pytest"
	@echo "  make coverage        - Run pytest with coverage report"
	@echo "  make lint            - ruff + eslint"
	@echo "  make typecheck       - mypy + tsc"
	@echo ""
	@echo "Docker:"
	@echo "  make docker-up       - docker compose up -d (db/redis/backend/worker/beat/frontend)"
	@echo "  make docker-down     - stop all containers"
	@echo "  make docker-logs     - tail logs"
	@echo "  make docker-build    - rebuild images"
	@echo ""
	@echo "Sync:"
	@echo "  make sync-fred       - Trigger FRED sync via API"
	@echo "  make sync-akshare    - Trigger AKShare sync via API"
	@echo "  make sync-all        - Trigger all enabled sources"

install:
	@if [ ! -d "$(VENV)" ]; then echo "Creating venv at $(VENV)"; $(PYTHON) -m venv "$(VENV)"; fi
	$(PIP) install --upgrade pip
	$(PIP) install -i https://pypi.tuna.tsinghua.edu.cn/simple -e "backend[dev]"

install-fe:
	cd frontend && npm install

dev:
	cd backend && $(UVICORN) app.main:app --reload --host 0.0.0.0 --port 8010

dev-fe:
	cd frontend && npm run dev

worker:
	cd backend && $(CELERY) -A app.tasks.celery_app worker --loglevel=info

beat:
	cd backend && $(CELERY) -A app.tasks.celery_app beat --loglevel=info

test:
	cd backend && $(PYTEST) tests/

coverage:
	cd backend && $(PYTEST) tests/ --cov=app --cov-report=term-missing

lint:
	cd backend && $(VENV)/bin/ruff check app tests || true
	cd frontend && npm run lint || true

typecheck:
	cd frontend && npx tsc -b

build:
	cd frontend && npm run build

docker-up:
	docker compose -f docker/docker-compose.yml --env-file docker/.env up -d

docker-down:
	docker compose -f docker/docker-compose.yml down

docker-logs:
	docker compose -f docker/docker-compose.yml logs -f --tail=100

docker-build:
	docker compose -f docker/docker-compose.yml build

# Sync helpers — requires backend running on :8010
ADMIN_USER ?= admin
ADMIN_PASS ?= test-pass
APIBASE ?= http://localhost:8010

sync-fred:
	$(eval TOKEN := $(shell curl -s -X POST $(APIBASE)/api/auth/login -H "Content-Type: application/json" -d '{"username":"$(ADMIN_USER)","password":"$(ADMIN_PASS)"}' | $(PYTHON) -c "import sys,json; print(json.load(sys.stdin)['access_token'])"))
	curl -s -X POST $(APIBASE)/api/sources/fred/sync -H "Authorization: Bearer $(TOKEN)" | $(PYTHON) -m json.tool

sync-akshare:
	$(eval TOKEN := $(shell curl -s -X POST $(APIBASE)/api/auth/login -H "Content-Type: application/json" -d '{"username":"$(ADMIN_USER)","password":"$(ADMIN_PASS)"}' | $(PYTHON) -c "import sys,json; print(json.load(sys.stdin)['access_token'])"))
	curl -s -X POST $(APIBASE)/api/sources/akshare/sync -H "Authorization: Bearer $(TOKEN)" | $(PYTHON) -m json.tool

sync-yahoo:
	$(eval TOKEN := $(shell curl -s -X POST $(APIBASE)/api/auth/login -H "Content-Type: application/json" -d '{"username":"$(ADMIN_USER)","password":"$(ADMIN_PASS)"}' | $(PYTHON) -c "import sys,json; print(json.load(sys.stdin)['access_token'])"))
	curl -s -X POST $(APIBASE)/api/sources/yahoo/sync -H "Authorization: Bearer $(TOKEN)" | $(PYTHON) -m json.tool

sync-all:
	$(eval TOKEN := $(shell curl -s -X POST $(APIBASE)/api/auth/login -H "Content-Type: application/json" -d '{"username":"$(ADMIN_USER)","password":"$(ADMIN_PASS)"}' | $(PYTHON) -c "import sys,json; print(json.load(sys.stdin)['access_token'])"))
	curl -s -X POST $(APIBASE)/api/sources/fred/sync -H "Authorization: Bearer $(TOKEN)"
	curl -s -X POST $(APIBASE)/api/sources/akshare/sync -H "Authorization: Bearer $(TOKEN)"
