#!/usr/bin/env sh

# some defaults
export NGINX_USER=${NGINX_USER:-nginx}
export LISTEN_PORT=${LISTEN_PORT:-8000}
export LISTEN_PORT_SSL=${LISTEN_PORT_SSL:-8443}
export DOMAIN=${DOMAIN:-localhost}
export CLIENT_MAX_BODY_SIZE=${CLIENT_MAX_BODY_SIZE:-30M}
export UPSTREAM_METHOD=${UPSTREAM_METHOD:-proxy}
export API_SERVICE_ADDRESS=${API_SERVICE_ADDRESS:-http://127.0.0.1:8080}
export ADMIN_SERVICE_ADDRESS=${ADMIN_SERVICE_ADDRESS:-http://127.0.0.1:8090}

# generate config
envsubst "
    \$NGINX_USER
    \$CLIENT_MAX_BODY_SIZE
    \$SSL_CRT_PATH
    \$SSL_KEY_PATH
    \$LISTEN_PORT
    \$LISTEN_PORT_SSL
    \$DOMAIN
    \$UPSTREAM_METHOD
    \$API_SERVICE_ADDRESS
    \$ADMIN_SERVICE_ADDRESS
" < /etc/nginx/tmpl/nginx.conf.tmpl > /etc/nginx/nginx.conf
cat /etc/nginx/nginx.conf
