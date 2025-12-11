#syntax=docker/dockerfile:1.2

FROM python:3.11-slim-bookworm as builder
# Needed for pycurl
ENV PYCURL_SSL_LIBRARY=openssl

RUN apt-get update \
  && apt-get install -y libpq-dev \
    tcl8.6-dev \
    zlib1g-dev \
    libjpeg-dev \
    libpcre3-dev \
    libffi-dev \
    libcurl4-openssl-dev \
    libssl-dev \
    libxml2-dev \
    libgeos-dev \
    curl \
    git \
  && rm -rf /var/lib/apt/lists/*

ADD src/requirements.txt /root/.cache/
RUN --mount=type=cache,id=mytd2-pip,target=/root/.cache/pip pip cache list
RUN --mount=type=cache,id=mytd2-pip,target=/root/.cache/pip pip install wheel==0.43.0 setuptools==69.5.1 \
    && pip install -r /root/.cache/requirements.txt


FROM python:3.11-slim-bookworm as app
ENV PYTHONUNBUFFERED=1
WORKDIR /code
VOLUME /var/run/mytd2/

# Fix for certificate errors when installing openjdk-11-jre
RUN mkdir -p /usr/share/man/man1 /etc/ssl/certs/java

RUN apt-get update \
  && apt-get install -y \
    libpq5 \
    libxml2 \
    binutils \
    libproj-dev \
    libpcre3-dev \
    gdal-bin \
    curl \
    gnupg2 \
    libglib2.0-0 \
    htop \
    unzip \
    git \
    # For some reason, this needs to be in a separate apt-get install statement
    && apt-get install -y default-jre-headless  \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /root/.cache /root/.cache
RUN  --mount=type=cache,id=mytd2-pip,target=/root/.cache/pip pip install -r /root/.cache/requirements.txt \
  && pip install uwsgitop==0.11

COPY patches /tmp/patches
RUN set -e; \
    SITE_PACKAGES_PATH=$(python -c "import site; print(site.getsitepackages()[0])"); \
    echo "Applying patches to: $SITE_PACKAGES_PATH"; \
    for patch_file in /tmp/patches/*.diff; do \
        patch -p1 -d "$SITE_PACKAGES_PATH" < "$patch_file"; \
    done

# configure application environment settings
ENV MEDIA_ROOT=/var/www/data/media \
    STATIC_ROOT=/var/www/data/static \
    SYSTEM_DATA_ROOT=/var/www/data/system \
    CELERY_BEAT_SCHEDULE_FILENAME=/var/run/mytd2/celerybeat-schedule

# Appdirs python package uses XDG_CACHE_HOME to obtain the .cache directory.
# On ECS this reulst to /root/.cache and gives "Permission denied" when trying to write to.
ENV XDG_CACHE_HOME=/tmp

ADD src /code/
CMD ["./serve.sh", "--ini", "mytd2/uwsgi.ini", "--show-config"]
