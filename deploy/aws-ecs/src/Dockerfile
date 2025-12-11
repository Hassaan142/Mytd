FROM python:3.8.1-alpine3.11

RUN apk add --update-cache \
    dos2unix \
  && rm -rf /var/cache/apk/*

RUN pip install \
    awscli==1.29.53 \
    boto3==1.24.79 \
    dictdiffer==0.8.1 \
    ntplib==0.4.0

WORKDIR /deploy/

ADD code-deploy-app-revision.json.tmpl /deploy/code-deploy-app-revision.json.tmpl
ADD task-defs /deploy/task-defs
COPY deploy-services.py /usr/local/bin/services
RUN dos2unix /usr/local/bin/services && chmod +x /usr/local/bin/services
CMD ["services", "-h"]