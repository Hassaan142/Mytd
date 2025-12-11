FROM nginx:1.13.8-alpine

#RUN touch /etc/apt/apt.conf.d/99fixbadproxy \
#  && echo "Acquire::http::Pipeline-Depth 0;" >> /etc/apt/apt.conf.d/99fixbadproxy \
#  && apt-get update \
#  && apt-get install -y \
#    openssl \
#    inotify-tools \
#  && rm -rf /var/lib/apt/lists/*
RUN apk add --no-cache shadow \
  openssl \
  inotify-tools

COPY script /usr/local/bin/
COPY conf /etc/nginx/

ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["nginx",  "-g", "daemon off;"]
