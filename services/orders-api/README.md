# E-commerce Orders API

Synthetic upstream Orders API for the GCP e-commerce data platform assignment.

## Endpoints

- GET /health
- GET /healthz
- GET /v1/orders
- GET /v1/chaos
- GET /docs
- GET /openapi.json

## Authentication

The API requires:

Authorization: Bearer <token>

The token is provided through the ORDERS_API_TOKEN environment variable.

In GCP, the token will be injected from Secret Manager.

## Orders API request

GET /v1/orders

Parameters:

- updated_after
- updated_before
- page_size
- page_token

The lower timestamp boundary is exclusive.
The upper timestamp boundary is inclusive.

## Synthetic data

Default configuration:

- 1,000,000 orders
- 60-day updated-date range
- 200,000 possible customer IDs
- Approximately 5% marketplace customer concentration
- Four order statuses
- Four currencies

Statuses:

- placed
- completed
- cancelled
- refunded

Currencies:

- USD
- EUR
- GBP
- INR

## Chaos configuration

CHAOS_ENABLED=true
CHAOS_SEED=20261228
CHAOS_429_RATE=0.10
CHAOS_5XX_RATE=0.03
CHAOS_SLOW_RATE=0.001
CHAOS_DUPLICATE_RATE=0.01
CHAOS_SLOW_SECONDS=31

The chaos behaviour is deterministic for a given request ID and seed.

## Local execution

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install pytest httpx
$env:ORDERS_API_TOKEN = "local-test-token"
$env:CHAOS_ENABLED = "false"
uvicorn main:app --reload --port 8080
```

## Local test

```powershell
python -m pytest -q
```

## Container build

```powershell
docker build -t orders-api:local .
```

## Container execution

```powershell
docker run --rm -p 8080:8080 -e ORDERS_API_TOKEN=local-test-token -e CHAOS_ENABLED=false orders-api:local
```

## Important implementation note

This service generates deterministic synthetic orders on demand. It does not use a persistent transactional order database. The pipeline will persist extraction responses in GCS and implement replay, deduplication, and late-arriving correction handling in subsequent components.

The in-process API rate limiter is per Cloud Run instance. The deployment will use a single instance for the assessment demonstration, while the extractor will also enforce a shared client-side rate limit for parallel backfills.
