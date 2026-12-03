.PHONY: test up down logs

test:
	python -m pytest tests/ --tb=short -q

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f web
