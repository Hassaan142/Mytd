-include Makefile.aliases

DOCKER_BUILD_IMAGE_NAME ?= mytrafficdata2/app

PROJECT_ROOT_PATH := $(abspath $(patsubst %/,%,$(dir $(lastword $(MAKEFILE_LIST)))))

all: install setup-dev
install: docker-build-backend docker-migrate-database docker-setup-superuser
run: docker-build-backend docker-migrate-database docker-run-all
test: docker-build-backend docker-run-test-backend run-test-argos-permanent-lambda docker-run-test-frontend
release: docker-build-backend publish-backend-to-ecr
deploy: release deploy-backend-to-ecs

export DOCKER_BUILDKIT ?= 1



docker-build-backend: generate_git_release_info
	docker build \
		--cache-from=$(DOCKER_BUILD_IMAGE_NAME) \
		--build-arg BUILDKIT_INLINE_CACHE=1 \
		--progress=plain \
		-t $(DOCKER_BUILD_IMAGE_NAME) \
		backend

docker-build-frontend:
	docker-compose run --rm frontend yarn build

build-frontend-local:
	cd frontend && yarn

docker-run-all:
	docker-compose up --remove-orphans

docker-run-all-localstack:
	docker-compose --env-file backend/localstack.env up --remove-orphans

docker-setup-superuser:
	docker-compose run --rm api python3 manage.py init-superuser

docker-migrate-database:
	docker-compose run --rm -e LOAD_ADMIN_APP=1 api python3 manage.py migrate $(x)

docker-make-migrations:
	docker-compose run --rm -e LOAD_ADMIN_APP=1 api python3 manage.py makemigrations $(x)

docker-make-messages:
	docker-compose run --rm api bash -c "apt-get update; apt-get install gettext -y; python3 manage.py makemessages -a"
	docker-compose run --rm frontend yarn makemessages

docker-compile-messages:
	docker-compose run --rm api bash -c "apt-get update; apt-get install gettext -y; python3 manage.py compilemessages"
	docker-compose run --rm frontend yarn compilemessages

docker-run-test-backend:
	docker-compose -f docker-compose.test.yml run --rm api-test
	docker-compose -f docker-compose.test.yml down

docker-run-test-frontend:
	docker-compose run --rm frontend bash -c "yarn test --watchAll=false && yarn typecheck && yarn lint"

run-test-argos-permanent-lambda:
	$(PYTHON) aws/stacks/assets/argos_permanent/tests/run-unittests.py

run-test-frontend-local: build-frontend-local
	cd frontend && \
	yarn test --watchAll=false && \
	yarn typecheck && \
	yarn lint

docker-run-python-shell:
	docker-compose run --rm api python3 manage.py shell_plus

docker-run-bash:
	docker-compose run --rm api /bin/bash

docker-add-pip-requirement:
ifndef PACKAGE
	$(error PACKAGE is not set)
endif
	@echo $(PACKAGE)
	docker run \
		--rm \
		-ti \
		-v $(PROJECT_ROOT_PATH)/backend/src/requirements.txt:/root/.cache/requirements.txt \
		-w /root/.cache/ \
		$(DOCKER_BUILD_IMAGE_NAME) \
		/bin/bash -c "pip install $(PACKAGE) && pip freeze > /root/.cache/requirements.txt"

publish-backend-to-ecr:
	make -C deploy/aws-ecs/ publish

deploy-backend-to-ecs:
	make -C deploy/aws-ecs/ deploy


RUNTIME_HELPERS_DIR = backend/src/runtime_helpers
ifeq ($(OS),Windows_NT)
    mkdir_cmd = powershell -c "New-Item -ItemType Directory -Force -Path $(RUNTIME_HELPERS_DIR)"
else
    mkdir_cmd = mkdir -p $(RUNTIME_HELPERS_DIR)
endif

generate_git_release_info:
	$(mkdir_cmd)
	git rev-parse --abbrev-ref HEAD > backend/src/runtime_helpers/git_info.txt
	git rev-parse --short=7 HEAD >> backend/src/runtime_helpers/git_info.txt

setup-dev:
	pip install -r requirements-dev.txt

	pre-commit install

PYTHON_OK := $(shell python --version 2>&1)
ifeq ('$(PYTHON_OK)','')
    PYTHON = python3
else
	PYTHON = python
endif
