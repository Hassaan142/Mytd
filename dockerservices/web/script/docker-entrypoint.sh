#!/bin/sh -e

export SSL_KEY_PATH="/etc/nginx/ssl/ssltermination.key"
export SSL_CRT_PATH="/etc/nginx/ssl/ssltermination.crt"

# change UID and GID of nginx user
export NGINX_USER=${NGINX_USER:-nobody}

# check for SSL key and certificates and generate default certificate if necessary
if [ ! -f ${SSL_KEY_PATH} ]; then
    if [ -f ${SSL_CRT_PATH} ]; then
        echo >&2 "crt (${SSL_CRT_PATH}) missing key (${SSL_KEY_PATH})"
        exit 1
    fi

    mkdir -p /etc/nginx/ssl/

    openssl req -x509 -newkey rsa:4096 -sha256 -nodes -keyout ${SSL_KEY_PATH} \
        -out ${SSL_CRT_PATH} -subj "/CN=${CSR_COMMON_NAME:-localhost}" -days 3650
fi
# echo certificate details
openssl x509 -in ${SSL_CRT_PATH} -text

# update nginx configuration from template
update-nginx-config.sh

exec "$@"
