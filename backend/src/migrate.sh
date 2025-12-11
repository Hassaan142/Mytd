#!/usr/bin/env bash
set -e

# wait for the database to be ready
python3 manage.py wait-for-db

# do initializations like CREATING the database and installing extensions
( set -x; python3 manage.py init-db )
# running any pending migrations
( set -x; python3 manage.py migrate --noinput )
# create a superuser if none exists
( set -x; python3 manage.py init-superuser )
