#!/usr/bin/env bash
set -e

: "${SERVICE_ID?SERVICE_ID is missing. Please provide the service id.}"

# echo public outbound IP
public_ip=$(curl -s -w "\n" 'https://api.ipify.org')
echo "Public IP is ${public_ip}"

default_user=${DEFAULT_USER:-nobody}
default_group=$(id -g -n "${default_user}")

# create the media folder and set permissions to default user
mkdir -p /var/www/data/media
chown -R "${default_user}":"${default_group}" /var/www/data/media
chmod 740 /var/www/data/media

# wait for the database to be ready
python3 manage.py wait-for-db

# serve application depending on $SERVICE_ID
if [[ ${SERVICE_ID} == celery* ]]; then
    celery_opts=("--uid=${default_user}" "--gid=${default_group}" "--loglevel=${CELERYD_LOG_LEVEL:-info}" "$@")

    if [[ ${SERVICE_ID} == 'celery-beat' ]]; then

	            if [[ -n ${CELERY_BEAT_SCHEDULE_FILENAME} ]]; then
			                chown -R "${default_user}":"${default_group}" "$(dirname "${CELERY_BEAT_SCHEDULE_FILENAME}")"
					        fi
    	  # serve celery beat
        celery -A "mytd2" beat "${celery_opts[@]}"   \
              --pidfile=

    else
        # serve celery worker
        celery -A "mytd2" worker "${celery_opts[@]}"

    fi

elif [[ ${SERVICE_ID} == 'api' ]] || [[ ${SERVICE_ID} == 'admin' ]]; then
    # collect static files for serving them using the web server
    ( set -x; python3 manage.py collectstatic --noinput --clear )

    ./migrate.sh

    # set UWSGI UID/GID/socket
    UWSGI_UID=$(id -u "${default_user}")
    UWSGI_GID=$(id -g "${default_user}")
    export UWSGI_UID
    export UWSGI_GID

    # check if we are running in AWS
    uuid=$(</sys/devices/virtual/dmi/id/product_uuid)
    echo "##### System UUID is ${uuid}"
    # check if UUID starts with EC (although check little endian);
    # if so we are probably running an EC2 instance or FARGATE container
    if [[ ${uuid} == EC* ]] || [[ ${uuid} == ??????EC* ]] || [[ ${uuid} == ec* ]] || [[ ${uuid} == ??????ec* ]]; then
        # obtain local ip which will be used by the ELB instance for health check monitoring
        # for meta data retrieval take a look at:
        # https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-instance-metadata.html#instancedata-data-retrieval
        local_ip=$(curl -s -f --connect-timeout 5 http://169.254.170.2/v2/metadata | \
          python3 -c "exec(\"import sys, json\ntry:\n  print(json.load(sys.stdin)['Containers'][0]['Networks'][0]['IPv4Addresses'][0])\nexcept:\n  pass\")")
        if [[ -n ${local_ip} ]]; then
            echo "##### EC instance local IP is ${local_ip}"
            export LOCAL_IP=${local_ip}
            # if obtaining the local EC2 IP succeed add the required health check routing to uWSGI
            # the health check will be available at //%{local_ip}/health and will return an empty 200 OK document
            uwsgi --ini mytd2/uwsgi.ini:serve-http-behind-elb
        fi
    fi

    # and create the socket for UWSGI communication
    export UWSGI_SOCKET=/var/run/mytd2/${SERVICE_ID}.sock
    touch "${UWSGI_SOCKET}"
    chown -R "${UWSGI_UID}":"${UWSGI_GID}" "$(dirname "${UWSGI_SOCKET}")"
    chmod 640 "${UWSGI_SOCKET}"

    # serve application using UWSGI
    uwsgi "$@"

elif [[ ${SERVICE_ID} == 'notebook' ]]; then
    mkhomedir_helper "$default_user"
    chsh -s /bin/bash "$default_user"
    chown -R "$default_user" .
    notebook_port=${NOTEBOOK_PORT:-8888}
    export NOTEBOOK_PORT="${notebook_port}"
    export NOTEBOOK_CUSTOM_DISPLAY_URL="http://${public_ip}:${notebook_port}"
    su "$default_user" -c 'DJANGO_ALLOW_ASYNC_UNSAFE=1 python3 manage.py shell_plus --notebook'

elif [[ ${SERVICE_ID} == 'argos-kinesis-output-consumer' ]]; then
  python3 manage.py run_argos_kinesis_consumer "$@"

else
    echo >&2 "Unknown SERVICE_ID: ${SERVICE_ID}!"
    exit 1
fi



