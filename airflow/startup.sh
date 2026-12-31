#!/bin/bash
# Runs on every boot: install Docker once, fetch the latest DAGs, start Airflow.
set -euxo pipefail
if ! command -v docker-compose >/dev/null; then
  apt-get update
  apt-get install -y docker.io docker-compose
fi
BUCKET=$(curl -s -H "Metadata-Flavor: Google" \
  http://metadata.google.internal/computeMetadata/v1/instance/attributes/code-bucket)
mkdir -p /opt/pipeline/logs
cd /opt/pipeline
rm -rf dags sql
gcloud storage cp -r "gs://$BUCKET/airflow/*" /opt/pipeline/
if [ ! -f .env ]; then
  umask 077
  for name in DB_PASSWORD SECRET_KEY ADMIN_PASSWORD; do
    echo "$name=$(openssl rand -hex 16)" >> .env
  done
  echo "ALERT_WEBHOOK_URL=" >> .env
fi
chown -R 50000:0 logs
chmod -R a+rX dags sql
docker-compose up -d
