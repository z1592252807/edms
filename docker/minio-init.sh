#!/bin/sh
set -eu
attempt=0
until mc alias set local http://minio:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" >/dev/null 2>&1; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 30 ]; then
        echo "MinIO did not become available within the initialization window" >&2
        exit 1
    fi
    sleep 2
done
mc mb --ignore-existing "local/$MINIO_BUCKET_NAME"
mc anonymous set none "local/$MINIO_BUCKET_NAME"
