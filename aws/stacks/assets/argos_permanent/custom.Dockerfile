#syntax=docker/dockerfile:1.2
# For LambdaRuntime: Define custom function directory
ARG FUNCTION_DIR="/function"
FROM python:3.8.18-slim-bullseye as builder
ARG FUNCTION_DIR

RUN apt-get update \
  && apt-get install -y \
    git \
    curl \
    binutils \
    libxml2 \
    curl \
    libgeos-dev \
    build-essential \
  && rm -rf /var/lib/apt/lists/*

RUN mkdir -p ${FUNCTION_DIR}

ADD track_counting_lambda/requirements.txt /tmp/
RUN --mount=type=cache,id=mytd2-near-realtime-pip,target=/root/.cache/pip pip install --target ${FUNCTION_DIR} -r /tmp/requirements.txt
RUN --mount=type=cache,id=mytd2-near-realtime-pip,target=/root/.cache/pip pip install --target ${FUNCTION_DIR} awslambdaric

FROM python:3.8.18-slim-bullseye as app
ARG FUNCTION_DIR

ENV PYTHONUNBUFFERED=1

RUN apt-get update \
  && apt-get install -y \
    libgeos-dev \
  && rm -rf /var/lib/apt/lists/*

# Copy in the built dependencies
COPY --from=builder ${FUNCTION_DIR} ${FUNCTION_DIR}

# Copy lambda function only
COPY track_counting_lambda/lambda_function.py ${FUNCTION_DIR}

# Copy supporting packages and add them to python path
COPY . ${FUNCTION_DIR}/custom_lambda_module
ENV PYTHONPATH=${FUNCTION_DIR}/custom_lambda_module

# Finalization
WORKDIR ${FUNCTION_DIR}
# For LambdaRuntime: Set runtime interface client as default command for the container runtime
ENTRYPOINT [ "/usr/local/bin/python", "-m", "awslambdaric" ]

CMD [ "lambda_function.handler" ]