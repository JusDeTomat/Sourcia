# Sourcia — common tasks. Run `make` to list them. Python runs through uv (https://docs.astral.sh/uv/).

BACKEND  := backend
FRONTEND := frontend
RUN      := uv run --directory $(BACKEND)
PORT     ?= 8000
TOKEN    ?= dev
# Optional AI service for `make eval-ai`, e.g. a local Ollama:
AI_URL   ?= http://localhost:11434/v1
AI_MODEL ?= qwen2.5:7b
AI_EMBED ?= bge-m3

.DEFAULT_GOAL := help
.PHONY: help install frontend dev run test lint format eval eval-holdout eval-typos eval-ai build package open console console-public docker clean

help: ## List the available tasks
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  \033[1m%-13s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## Install the Python (uv) and Node dependencies
	uv sync
	./$(FRONTEND)/deps.sh

frontend: ## Build the interface into backend/static
	./$(FRONTEND)/deps.sh
	cd $(FRONTEND) && npm run build

dev: frontend ## Start the server with auto-reload, to work in a browser
	@echo "Open http://127.0.0.1:$(PORT)/api/open?token=$(TOKEN)"
	SOURCIA_DESKTOP_TOKEN=$(TOKEN) SOURCIA_DATA_DIR=./data $(RUN) uvicorn app.main:app --host 127.0.0.1 --port $(PORT) --reload

run: frontend ## Start the desktop app from the sources (native window)
	uv run desktop/sourcia_desktop.py

test: ## Run the test suite (includes the answer quality guard)
	uv run pytest -q

lint: ## Check the Python code (ruff)
	uv run ruff check .
	uv run ruff format --check .

format: ## Format the Python code
	uv run ruff check --fix .
	uv run ruff format .

eval: ## Answer quality on the tuning questions, with every failure
	$(RUN) python -m eval.run -v

eval-holdout: ## Answer quality on questions never used for tuning
	$(RUN) python -m eval.run --holdout -v

eval-typos: ## Answer quality on questions with spelling mistakes
	$(RUN) python -m eval.run --typos -v

eval-ai: ## Answer quality with an AI service (default: Ollama qwen2.5:7b + bge-m3)
	EVAL_LLM_BASE_URL=$(AI_URL) EVAL_LLM_MODEL=$(AI_MODEL) EVAL_EMBEDDING_MODEL=$(AI_EMBED) \
		$(RUN) python -m eval.run --holdout -v

build: ## Build the app to distribute (macOS: dist/Sourcia.app, Linux: dist/Sourcia/)
	./desktop/build.sh

package: build ## Build the app and its ZIP to upload in the company console (Deployment page)
ifeq ($(shell uname),Darwin)
	rm -f dist/Sourcia-macOS.zip
	ditto -c -k --sequesterRsrc --keepParent dist/Sourcia.app dist/Sourcia-macOS.zip
	@echo "✓ dist/Sourcia-macOS.zip"
else
	cd dist && rm -f Sourcia-Linux.zip && zip -qry Sourcia-Linux.zip Sourcia
	@echo "✓ dist/Sourcia-Linux.zip"
endif

console: frontend ## Start the company console on this computer, reachable from the network
	SOURCIA_DATA_DIR=./console-data $(RUN) python -m app.serve --host 0.0.0.0 --port $(PORT)

console-public: frontend ## The company console, also reachable from outside the network (Tailscale Funnel)
	SOURCIA_DATA_DIR=./console-data $(RUN) python -m app.serve --host 0.0.0.0 --port $(PORT) --public

open: ## Open the built app (macOS)
	open dist/Sourcia.app

docker: ## Start Sourcia as a server in Docker (see docker-compose.yml)
	docker compose up --build -d
	@docker compose logs sourcia | grep "open?token=" || true

clean: ## Remove build outputs (keeps the virtual environment and your data)
	rm -rf build dist $(BACKEND)/static desktop/assets/Sourcia.icns .ruff_cache
	find $(BACKEND) -name __pycache__ -type d -prune -exec rm -rf {} +
