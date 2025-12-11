#!/usr/bin/env sh

while true
do
        inotifywait -e close_write /etc/nginx/tmpl/
        sleep 1
        update-nginx-config.sh
        nginx -t
        if [ $? -eq 0 ]
        then
            nginx -s reload
        fi
done &

nginx "$@"
