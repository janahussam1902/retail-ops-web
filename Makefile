export RETAIL_OPS_ENVIRONMENT ?= local

.PHONY: install migrate seed run test lint

install:
	pip install -c constraints.txt -e ".[dev]"

migrate:
	alembic upgrade head

seed:
	python -m retail_ops.cli.seed

run:
	uvicorn retail_ops.app:app --reload

test:
	pytest

lint:
	ruff check src migrations

