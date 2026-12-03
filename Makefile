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
.PHONY: help install frontend dev run test lint format eval eval-holdout eval-typos eval-ai build package open console console-public console-start console-stop docker clean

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

package: ## The ZIPs of every system to upload in the company console (dist/Sourcia-{macOS,Windows,Linux}.zip)
	./desktop/package.sh

console: frontend ## Start the company console on this computer, reachable from the network
	SOURCIA_DATA_DIR=./console-data $(RUN) python -m app.serve --host 0.0.0.0 --port $(PORT)

console-public: frontend ## The company console, also reachable from outside the network (Tailscale Funnel)
	SOURCIA_DATA_DIR=./console-data $(RUN) python -m app.serve --host 0.0.0.0 --port $(PORT) --public

CONSOLE_LOG := $(BACKEND)/console-data/console.log

console-start: frontend ## The public console in the background: keeps running when the terminal closes (stop: make console-stop)
	@if lsof -ti tcp:$(PORT) >/dev/null; then echo "A console is already running on port $(PORT): make console-stop, then again."; exit 1; fi
	@mkdir -p $(BACKEND)/console-data
	@SOURCIA_DATA_DIR=./console-data nohup $(RUN) python -m app.serve --host 0.0.0.0 --port $(PORT) --public \
		> $(CONSOLE_LOG) 2>&1 & pid=$$!; \
	until grep -q "Public address" $(CONSOLE_LOG); do \
		kill -0 $$pid 2>/dev/null || { cat $(CONSOLE_LOG); exit 1; }; \
		grep -q "login.tailscale.com" $(CONSOLE_LOG) && [ ! -e $(CONSOLE_LOG).asked ] && grep -A1 "allow Funnel" $(CONSOLE_LOG) && touch $(CONSOLE_LOG).asked; \
		sleep 1; \
	done; rm -f $(CONSOLE_LOG).asked
	@sed -n '/^Sourcia is running/,$$p' $(CONSOLE_LOG) | grep -v '"lvl"'
	@echo "\nThe console runs in the background (log: $(CONSOLE_LOG)). Stop it: make console-stop"

console-stop: ## Stop the console started with make console-start
	@lsof -ti tcp:$(PORT) | xargs kill 2>/dev/null && echo "Console stopped." || echo "No console running on port $(PORT)."

open: ## Open the built app (macOS)
	open dist/Sourcia.app

docker: ## Start Sourcia as a server in Docker (see docker-compose.yml)
	docker compose up --build -d
	@docker compose logs sourcia | grep "open?token=" || true

clean: ## Remove build outputs (keeps the virtual environment and your data)
	rm -rf build dist $(BACKEND)/static desktop/assets/Sourcia.icns .ruff_cache
	find $(BACKEND) -name __pycache__ -type d -prune -exec rm -rf {} +
