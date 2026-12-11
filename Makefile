.PHONY: setup run test lint
setup:
	python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
run:
	set -a && . ./.env && set +a && .venv/bin/uvicorn lifed.app:create_app --factory --reload
test:
	.venv/bin/pytest -q
lint:
	.venv/bin/ruff check .
