#!/usr/bin/env bash
set -ex

: "${S3BUCKET:?S3BUCKET is not set or empty.}"
: "${SENTRY_AUTH_TOKEN:?SENTRY_AUTH_TOKEN is not set or empty.}"

SENTRY_RELEASE=$(python -c "import json; f = open('src/generatedReleaseInfo.json'); print(json.load(f)['release']); f.close()")
echo "$SENTRY_RELEASE";
sentry-cli releases new "$SENTRY_RELEASE"
# shellcheck disable=SC2088
sentry-cli releases files "$SENTRY_RELEASE" upload-sourcemaps build/static/js \
    --url-prefix '~/static/js' --no-rewrite
sentry-cli releases finalize "$SENTRY_RELEASE"

aws s3 sync build s3://"$S3BUCKET" \
    --delete \
    --cache-control max-age=31536000,public
aws s3 cp s3://"$S3BUCKET"/index.html s3://"$S3BUCKET"/index.html \
    --metadata-directive REPLACE \
    --cache-control max-age=0,no-cache,must-revalidate \
    --content-type text/html \
    --acl public-read