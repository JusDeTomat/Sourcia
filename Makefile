# Sourcia — common tasks. Run `make` to list them.

BACKEND  := backend
FRONTEND := frontend
VENV     := $(BACKEND)/.venv
PY       := $(VENV)/bin/python
PORT     ?= 8000
TOKEN    ?= dev
# Optional AI service for `make eval-ai`, e.g. a local Ollama:
AI_URL   ?= http://localhost:11434/v1
AI_MODEL ?= qwen2.5:7b
AI_EMBED ?= bge-m3

UV := $(shell command -v uv 2>/dev/null)

.DEFAULT_GOAL := help
.PHONY: help install frontend dev run test eval eval-holdout eval-typos eval-ai build open clean

help: ## List the available tasks
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  \033[1m%-13s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

$(PY):
ifdef UV
	uv venv -q --python 3.12 $(VENV)
else
	python3.12 -m venv $(VENV)
endif

install: $(PY) ## Install the Python and Node dependencies
ifdef UV
	uv pip install -q --python $(PY) -r $(BACKEND)/requirements-dev.txt
else
	$(PY) -m pip install -q -r $(BACKEND)/requirements-dev.txt
endif
	cd $(FRONTEND) && npm install --no-audit --no-fund

frontend: ## Build the interface into backend/static
	cd $(FRONTEND) && npm run build

dev: frontend ## Start the server with auto-reload, to work in a browser
	@echo "Open http://127.0.0.1:$(PORT)/api/open?token=$(TOKEN)"
	cd $(BACKEND) && SOURCIA_DESKTOP_TOKEN=$(TOKEN) SOURCIA_DATA_DIR=./data .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port $(PORT) --reload

run: frontend ## Start the desktop app from the sources (native window)
	$(PY) desktop/sourcia_desktop.py

test: ## Run the test suite (includes the answer quality guard)
	cd $(BACKEND) && .venv/bin/python -m pytest -q

eval: ## Answer quality on the tuning questions, with every failure
	cd $(BACKEND) && .venv/bin/python -m eval.run -v

eval-holdout: ## Answer quality on questions never used for tuning
	cd $(BACKEND) && .venv/bin/python -m eval.run --holdout -v

eval-typos: ## Answer quality on questions with spelling mistakes
	cd $(BACKEND) && .venv/bin/python -m eval.run --typos -v

eval-ai: ## Answer quality with an AI service (default: Ollama qwen2.5:7b + bge-m3)
	cd $(BACKEND) && EVAL_LLM_BASE_URL=$(AI_URL) EVAL_LLM_MODEL=$(AI_MODEL) EVAL_EMBEDDING_MODEL=$(AI_EMBED) \
		.venv/bin/python -m eval.run --holdout -v

build: ## Build the app to distribute (macOS: dist/Sourcia.app, Linux: dist/Sourcia/)
	./desktop/build.sh

open: ## Open the built app (macOS)
	open dist/Sourcia.app

clean: ## Remove build outputs (keeps the virtual environments and your data)
	rm -rf build dist $(BACKEND)/static desktop/assets/Sourcia.icns
	find $(BACKEND) -name __pycache__ -type d -prune -exec rm -rf {} +
