.PHONY: up down seed test lint typecheck evals eval-gate smoke load chaos docs docs-serve frontend

up:            ## start everything (Postgres, Redis, web, workers, beat, frontend)
	docker compose up -d --build
	docker compose exec web python manage.py seed_demo

down:
	docker compose down

seed:
	docker compose exec web python manage.py seed_demo

lint:          ## ruff + import-linter + frontend lint
	docker compose run --rm web sh -c "ruff check . && ruff format --check . && lint-imports"
	docker run --rm -v "$$PWD/frontend":/app -w /app node:22-alpine sh -c "npm ci --no-audit --no-fund && npm run lint"

typecheck:     ## mypy --strict (stop the workers first: it needs memory)
	docker compose run --rm web mypy apps config

test:          ## backend tests with coverage gate (85%) + frontend tests
	docker compose run --rm web pytest tests
	docker run --rm -v "$$PWD/frontend":/app -w /app node:22-alpine sh -c "npm ci --no-audit --no-fund && npm test"

evals:         ## plumbing evals on the rule-based stand-in. Real model: EVAL_LLM_PROVIDER=OPENROUTER EVAL_AGENT_MODEL=... make evals
	docker compose run --rm -e EVAL_LLM_PROVIDER -e EVAL_AGENT_MODEL -e OPENROUTER_API_KEY web pytest evals -m eval --no-cov

eval-gate:
	python3 scripts/eval_gate.py

smoke:         ## end-to-end journey over real HTTP against the running stack
	python3 scripts/live_smoke.py

load:
	python3 scripts/load_test.py 40 20

chaos:         ## kill workers, restart Redis and Postgres, assert nothing is lost
	python3 scripts/chaos_test.py

docs:          ## regenerate diagrams and reference pages from the code, then build the site (needs the stack running)
	docker compose exec -T web python manage.py gen_docs
	python3 scripts/gen_reference.py
	.venv-docs/bin/mkdocs build --strict

docs-serve:    ## preview the docs at http://localhost:8001 (one-time: python3 -m venv .venv-docs && .venv-docs/bin/pip install -r docs/requirements.txt)
	.venv-docs/bin/mkdocs serve -a localhost:8001

frontend:
	docker run --rm -v "$$PWD/frontend":/app -w /app node:22-alpine sh -c "npm ci --no-audit --no-fund && npm run build"
