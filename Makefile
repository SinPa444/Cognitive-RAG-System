.PHONY: install install-local run test lint format docker-up

install:
	pip install -e ".[dev]"

install-local:
	pip install -e ".[vector,documents,rss,ollama,local-hf,dev]"

run:
	uvicorn cognitive_rag.api:app --host 0.0.0.0 --port 8000 --reload

test:
	pytest

lint:
	ruff check .

format:
	ruff format .

docker-up:
	docker compose up --build
