.PHONY: help build up down logs migrate shell test clean

help:
	@echo "AURORA-NAV Development Commands"
	@echo "================================"
	@echo "make build       - Build all Docker containers"
	@echo "make up          - Start all services"
	@echo "make down        - Stop all services"
	@echo "make logs        - View logs from all services"
	@echo "make migrate     - Run database migrations"
	@echo "make makemigrations - Create new migration"
	@echo "make shell       - Open backend shell"
	@echo "make test        - Run backend tests"
	@echo "make clean       - Remove all containers and volumes"

build:
	docker-compose build

up:
	docker-compose up -d
	@echo "Services starting..."
	@echo "Backend: http://localhost:8000"
	@echo "Frontend: http://localhost:3000"
	@echo "API Docs: http://localhost:8000/api/v1/docs"

down:
	docker-compose down

logs:
	docker-compose logs -f

migrate:
	docker-compose exec backend alembic upgrade head

makemigrations:
	docker-compose exec backend alembic revision --autogenerate -m "$(m)"

shell:
	docker-compose exec backend python

test:
	docker-compose exec backend pytest

clean:
	docker-compose down -v
	docker-compose rm -f
