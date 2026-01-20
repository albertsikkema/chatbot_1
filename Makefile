.PHONY: run clean lint format test test-all test-unit test-integration coverage install-hooks hooks-update

run:
	cd backend && uv run fastapi dev

clean: lint format

lint:
	cd backend && uv run ruff check . --fix

format:
	cd backend && uv run ruff format .

test:
	cd backend && uv run pytest -m 'not slow' --cov --cov-report=term-missing

test-all:
	cd backend && uv run pytest --cov --cov-report=term-missing --cov-report=html

test-unit:
	cd backend && uv run pytest -m unit

test-integration:
	cd backend && uv run pytest -m integration

# Pre-commit hooks
install-hooks:
	@command -v pre-commit >/dev/null 2>&1 || uv tool install pre-commit --with pre-commit-uv
	pre-commit install
	pre-commit install --hook-type pre-push

hooks-update:
	pre-commit autoupdate
