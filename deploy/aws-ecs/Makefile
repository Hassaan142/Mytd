APP_SOURCE_IMAGE_NAME = mytrafficdata2/app
APP_VERSION = $(shell git rev-parse --short HEAD)
AWS_REGISTRY_URL = $(AWS_ACCOUNT_ID).dkr.ecr.$(AWS_DEFAULT_REGION).amazonaws.com
AWS_APP_REGISTRY_URL = $(AWS_REGISTRY_URL)/mytrafficdata2/app
AWS_CLI_IMAGE = amazon/aws-cli:2.0.12
AWS_DEPLOY_DOCKER_ENV_FILE = deploy.conf.env
AWS_DEPLOY_DOCKER_SRC = src
AWS_DEPLOY_DOCKER_IMAGE = mytrafficdata2/aws-ecs-deploy

MAKEFILE_PATH := $(abspath $(lastword $(MAKEFILE_LIST)))
PROJECT_PATH  := $(dir $(MAKEFILE_PATH))/../../


define aws-deploy
	docker run \
		-v $(PROJECT_PATH)dockerservices:/services \
		--env-file=$(AWS_DEPLOY_DOCKER_ENV_FILE) \
		-e SERVICE_ID=$(SERVICE_ID) \
		-e ENVIRONMENT=$(ENVIRONMENT) \
		-e LOG_LEVEL=$(AWS_DEPLOY_LOG_LEVEL) \
		-e DRY_RUN=$(AWS_DEPLOY_DRY_RUN) \
		-e WAIT_UNTIL_TASK_RUNNING=$(AWS_DEPLOY_WAIT_UNTIL_TASK_RUNNING) \
		-e WAIT_UNTIL_LOG_MESSAGE_MATCHES_PATTERN=$(AWS_DEPLOY_WAIT_UNTIL_LOG_MESSAGE_MATCHES_PATTERN) \
		-e AWS_ACCESS_KEY_ID=$(AWS_ACCESS_KEY_ID) \
		-e AWS_SECRET_ACCESS_KEY=$(AWS_SECRET_ACCESS_KEY) \
		-e AWS_DEFAULT_REGION=$(AWS_DEFAULT_REGION) \
		--rm $(AWS_DEPLOY_DOCKER_IMAGE):latest $(1)
endef

publish: tag repo-login
	docker push $(AWS_APP_REGISTRY_URL):$(APP_VERSION)
	docker push $(AWS_APP_REGISTRY_URL):latest

tag:
	docker tag $(APP_SOURCE_IMAGE_NAME):latest $(AWS_APP_REGISTRY_URL):latest
	docker tag $(APP_SOURCE_IMAGE_NAME):latest $(AWS_APP_REGISTRY_URL):$(APP_VERSION)

deploy: deploy-api-service \
		deploy-tus-service \
		deploy-celery-service \
		deploy-celery-beat-service \
		deploy-revpro-service \
		deploy-argos-kinesis-output-consumer-service

deploy-dry: AWS_DEPLOY_LOG_LEVEL=DEBUG
deploy-dry: AWS_DEPLOY_DRY_RUN=1
deploy-dry: deploy

create: create-api-service \
		create-admin-service \
		create-tus-service \
		create-celery-service \
		create-celery-beat-service \
		create-revpro-service \
		create-argos-kinesis-output-consumer-service

create-dry: AWS_DEPLOY_LOG_LEVEL=DEBUG
create-dry: AWS_DEPLOY_DRY_RUN=1
create-dry: create

build-deploy-image:
	docker build -t $(AWS_DEPLOY_DOCKER_IMAGE):latest $(AWS_DEPLOY_DOCKER_SRC)

repo-login:
	docker run \
		-e AWS_DEFAULT_REGION=$(AWS_DEFAULT_REGION) \
		-e AWS_ACCESS_KEY_ID=$(AWS_ACCESS_KEY_ID) \
		-e AWS_SECRET_ACCESS_KEY=$(AWS_SECRET_ACCESS_KEY) \
		--rm -ti $(AWS_CLI_IMAGE) ecr get-login-password | docker login \
		--username AWS --password-stdin $(AWS_REGISTRY_URL)

# SERVICES
deploy-api-service: SERVICE_ID=api
deploy-api-service: build-deploy-image
	$(call aws-deploy, services deploy-blue-green)

deploy-admin-service: SERVICE_ID=admin
deploy-admin-service: build-deploy-image
	$(call aws-deploy, services deploy-blue-green)

deploy-celery-service: SERVICE_ID=celery
deploy-celery-service: build-deploy-image
	$(call aws-deploy, services deploy-rolling)

deploy-celery-beat-service: SERVICE_ID=celery-beat
deploy-celery-beat-service: build-deploy-image
	$(call aws-deploy, services deploy-rolling)

deploy-revpro-service: SERVICE_ID=revpro
deploy-revpro-service: build-deploy-image
	$(call aws-deploy, services deploy-rolling --config-s3-mount-path-map="/services/revpro/conf/templates=/etc/nginx/templates;/services/grafana/conf=/etc/grafana/")

deploy-tus-service: SERVICE_ID=tus
deploy-tus-service: build-deploy-image
	$(call aws-deploy, services deploy-rolling)

deploy-argos-kinesis-output-consumer-service: SERVICE_ID=argos-kinesis-output-consumer
deploy-argos-kinesis-output-consumer-service: build-deploy-image
	$(call aws-deploy, services deploy-rolling)

run-notebook-task: SERVICE_ID=notebook
run-notebook-task: AWS_DEPLOY_WAIT_UNTIL_TASK_RUNNING=1
run-notebook-task: AWS_DEPLOY_WAIT_UNTIL_LOG_MESSAGE_MATCHES_PATTERN="http ?token= -NotebookApp"
run-notebook-task: build-deploy-image
	$(call aws-deploy, services run-task)

run-migrate-task: SERVICE_ID=migrate
run-migrate-task: build-deploy-image
	$(call aws-deploy, services run-task)

create-api-service: SERVICE_ID=api
create-api-service: build-deploy-image
	$(call aws-deploy, services create-blue-green)

create-admin-service: SERVICE_ID=admin
create-admin-service: build-deploy-image
	$(call aws-deploy, services create-blue-green)

create-celery-service: SERVICE_ID=celery
create-celery-service: build-deploy-image
	$(call aws-deploy, services create-rolling-bg)

create-celery-beat-service: SERVICE_ID=celery-beat
create-celery-beat-service: build-deploy-image
	$(call aws-deploy, services create-rolling-bg)

create-tus-service: SERVICE_ID=tus
create-tus-service: build-deploy-image
	$(call aws-deploy, services create-rolling-bg --load-balancer)

# Grafana container does not have load balancer associated.
# To associate:
#   * manually add target group with health check path /api/health
#   * manually add LB listener for target group
#   * call update service with `--load-balancers` using aws cli, e.g.:
# aws ecs update-service \
#  --cluster=mytrafficdata2-cluster \
#  --service=arn:aws:ecs:eu-central-1:475614049024:service/mytrafficdata2-cluster/fargate-mytd2-revpro-service \
#  --load-balancers \
#    targetGroupArn=arn:aws:elasticloadbalancing:eu-central-1:475614049024:targetgroup/tg-fargate-mytd2-revpro-servi-1/b45965fa2f53df70,\
#	 containerName=revpro-app,containerPort=80 \
#    targetGroupArn=arn:aws:elasticloadbalancing:eu-central-1:475614049024:targetgroup/tg-fargate-mytd2-grafana/29ebe50b8bd830ba,\
#    containerName=grafana-app,containerPort=3000
create-revpro-service: SERVICE_ID=revpro
create-revpro-service: build-deploy-image
	$(call aws-deploy, services create-rolling-bg \
		--load-balancer \
		--config-s3-mount-path-map="/services/revpro/conf/templates=/etc/nginx/templates;/services/grafana/conf=/etc/grafana/" \
		--depends-on=api \
	)

create-argos-kinesis-output-consumer-service: SERVICE_ID=argos-kinesis-output-consumer
create-argos-kinesis-output-consumer-service: build-deploy-image
	$(call aws-deploy, services create-rolling-bg)
