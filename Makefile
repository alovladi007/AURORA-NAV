.DEFAULT_GOAL := help
COMPOSE ?= docker compose
.PHONY: help build up down logs migrate makemigrations shell test clean monitor

help:
	@echo "Local AURORA-NAV commands"
	@echo "make up             Build, migrate and wait for healthy services"
	@echo "make monitor        Start with monitoring (set GRAFANA_ADMIN_PASSWORD)"
	@echo "make build          Build the local Docker images"
	@echo "make down           Stop the stack, keeping data volumes"
	@echo "make logs           Follow service logs"
	@echo "make migrate        Run pending Alembic migrations"
	@echo "make makemigrations m='description'   Generate migration"
	@echo "make shell          Open the backend Python shell"
	@echo "make test           Run offline API tests in a test image"
	@echo "make clean          Remove the local containers and data volumes"

build:
	$(COMPOSE) build

up:
	bash start-integrated.sh

monitor:
	bash start-integrated.sh --monitoring

down:
	$(COMPOSE) down --remove-orphans

logs:
	$(COMPOSE) logs -f

migrate:
	$(COMPOSE) run --rm migrate

makemigrations:
	$(COMPOSE) exec backend alembic revision --autogenerate -m "$(m)"

shell:
	$(COMPOSE) exec backend python

test:
	$(COMPOSE) --profile tests run --rm --no-deps --build tests

clean:
	$(COMPOSE) down --volumes --remove-orphans
