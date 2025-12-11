# myTD2 Frontend

# Installation

     yarn

# Start development server

    $ yarn start

# Build

    $ yarn build
    
# Test

## Linting

    $ yarn lint

## Typecheck

    $ yarn typecheck

## Run tests

    $ yarn test

## Full Tests (Linting, Typecheck, Tests)

    $ yarn full-test

# Configuration

Common configuration from `.env` and `.env.development` can be overwritten in `.env.development.local` (in development mode) or `.env.production.local` (for production mode).


# Translations

We work using standard gettext technology. The configuration about which languages are available is stored in `./src/i18n/languageConfig.js`

To add translations strings:

1) Gather text from source code
2) Edit texts
3) Compile translation files

## Gather text from source code

    $ yarn makemessages

The results are placed in the gettext template file `./src/i18n/messages.pot`.

## Edit texts

Take the PO editor our choice (MacOS: https://poedit.net/download) and edit language files. Don't forget to update the specific language file with the latest `message.pot` file.

## Compile translation files

    $ yarn compilemessages

# Deploy (AWS S3/CloudFront)

Use `s3deploy.sh`. This will also create a new sentry release including source maps upload.

* Build the project using `yarn`. Ensure to provide correct `REACT_APP_API_ROOT` environment variable to `yarn`. See [Build](#build) and [Configuration](#configuration).

* Log in to AWS (AWS configuration required: https://docs.aws.amazon.com/de_de/cli/latest/userguide/cli-chap-getting-started.html)
```
    $ eval $(aws ecr get-login --no-include-email --region eu-central-1)
```
* Deploy to S3 (using `$S3BUCKET` env variable)
```
    $ SENTRY_AUTH_TOKEN=xxx S3BUCKET=com.mytrafficdata2.prod ./s3deploy.sh
```

# Docker

## Build

    $ docker build -t mytrafficdata2/frontend:latest .
    
## Deploy

    $ docker run \
        -p 8444:443 \
        -v /path/to/external/ssl/:/etc/nginx/external/ \
        -e API_ROOT=https://api.mytrafficdata2.local:8443/v1/ \
        -e MEDIA_HOST=media.mytrafficdata2.local:8443 \
        -e SERVER_NAME="~^(www\.)?mytrafficdata2\.local$" \
        mytrafficdata2/frontend:latest
