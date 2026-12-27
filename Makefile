PY := .venv/bin/python
DESK := $(PY) -m discovery
SYMBOLS ?= BTCUSDT ETHUSDT SOLUSDT
TF ?= 1d
TARGET ?= up10
ARGS ?=

.PHONY: install dev db-migrate test lint backfill scan features backtest train evaluate paper-trade report dashboard verify demo worker
install:
	uv sync --frozen
	cd dashboard && npm ci
dev:
	$(DESK) api
db-migrate:
	$(DESK) migrate
test:
	$(PY) -m pytest -q -o addopts=--tb=short
	cd dashboard && npm run test:reports && npm run test:discovery
lint:
	.venv/bin/ruff format --check discovery tests/discovery
	.venv/bin/ruff check discovery tests/discovery
	.venv/bin/mypy discovery
	cd dashboard && ./node_modules/.bin/tsc --noEmit --incremental false
backfill:
	$(DESK) backfill $(SYMBOLS) --tf $(TF) $(ARGS)
scan:
	$(DESK) collect $(SYMBOLS) --tf $(TF)
worker:
	$(DESK) worker $(ARGS)
features backtest evaluate report:
	$(DESK) $@ --tf $(TF) $(ARGS)
train:
	$(DESK) train --tf $(TF) --target $(TARGET) $(ARGS)
paper-trade:
	$(DESK) start
dashboard:
	cd dashboard && npm run dev:next -- --hostname 127.0.0.1
verify: lint test
demo:
	uv run --frozen python -m discovery demo
