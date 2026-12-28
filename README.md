# GCP E-Commerce Data Engineering Platform
## 1. Project Overview

An end-to-end, production-oriented e-commerce data engineering platform built on Google Cloud Platform (GCP).

The platform ingests synthetic e-commerce data from APIs and scheduled files, processes it using PySpark, stores curated datasets in BigQuery, and exposes analytical and operational outputs.

The implementation focuses on reliability, scalability, security, data quality, governance, and cost optimization.

## 2. Technology Stack

| Area | Technology |
|---|---|
| Cloud Platform | Google Cloud Platform |
| Infrastructure as Code | Terraform |
| Programming | Python |
| API Services | FastAPI |
| Containerization | Docker |
| Data Processing | PySpark |
| Data Lake | Google Cloud Storage |
| Data Warehouse | BigQuery |
| Orchestration | Apache Airflow |
| Scheduling | Cloud Scheduler |
| Monitoring | Cloud Monitoring |
| Secrets | Secret Manager |
| Testing | Pytest |
| Version Control | Git and GitHub |

## 3. Architecture

The platform follows a layered data architecture:

1. Source Layer: Orders API and scheduled file generation.
2. Landing Layer: Incoming source files in Cloud Storage.
3. Raw Layer: Immutable source extracts and API responses.
4. Processing Layer: PySpark transformations and validation.
5. Curated Layer: Cleaned and conformed BigQuery tables.
6. Mart Layer: Business-ready analytical datasets.
7. Serving Layer: Order status and controlled PII lookup APIs.

Architecture diagram will be added after infrastructure implementation.

## 4. Data Sources

The platform uses synthetic data only.

- Orders API
- Order items CSV files
- Customer snapshots
- Product reference data
- Daily foreign exchange rates

The implementation will support late-arriving records, duplicate events, malformed files, schema changes, API failures, and historical corrections.

## 5. Data Engineering Capabilities

- Incremental API extraction and pagination.
- Retry handling and rate limiting.
- Idempotent ingestion and processing.
- PySpark transformations and deterministic deduplication.
- Data quality validation and quarantine.
- Late-arriving data handling.
- Historical backfills and replay.
- Financial reconciliation.
- Slowly Changing Dimension Type 2.
- Incremental BigQuery MERGE operations.

## 6. Analytics

The platform will provide business analytics covering:

- Daily orders and revenue by region.
- Repeat customers.
- Daily revenue growth.
- Top-selling products.
- Financial reconciliation exceptions.
- Historical customer-region revenue.
- Repeat purchase rates.
- Consent-based marketing audiences.

## 7. Security and Governance

- Synthetic personal information only.
- Tokenization of customer identifiers.
- Restricted PII storage.
- IAM-based least-privilege access.
- Secret Manager for sensitive configuration.
- Audited PII lookup.
- Consent management.
- Customer deletion workflows.
- Data classification and documentation.

## 8. Reliability and Observability

The platform will implement:

- Structured application logging.
- Pipeline run identifiers.
- Data freshness monitoring.
- Data quality metrics.
- Failure alerts.
- Retry and recovery mechanisms.
- Operational runbooks.

## 9. Testing

Testing will cover:

- Unit and integration tests.
- API failure and retry scenarios.
- Duplicate and partial ingestion.
- Historical backfills.
- Late-arriving data.
- Schema evolution.
- Data quality failures.
- Access-control enforcement.
- Customer deletion.

## 10. Infrastructure and Deployment

All supported GCP resources will be provisioned using Terraform.

Deployment instructions, configuration, infrastructure outputs, and teardown procedures will be documented after implementation.

## 11. Repository Structure

```text
infra/
services/
  orders-api/
  file-generator/
  orders-extractor/
  status-api/
  pii-lookup/
spark/
  jobs/
  schemas/
dags/
sql/
  staging/
  curated/
  marts/
contracts/
tests/
  unit/
  integration/
  e2e/
scripts/
docs/
  architecture/
  runbook/
  evidence/
requirements.txt
.gitignore
.env.example
README.md
```

## 12. Project Status

**Current status:** Initial repository and development environment setup completed.

Implementation, deployment evidence, test results, cost reporting, and operational documentation will be added as the project progresses.

## 13. Cost Management

The project will use budget alerts, resource lifecycle controls, scale-to-zero where supported, and documented teardown procedures.

Actual GCP expenditure will be reported after implementation.

## 14. Reproducibility

The final submission will include:

- Infrastructure deployment instructions.
- Application setup instructions.
- Data pipeline execution instructions.
- Historical replay procedures.
- Test execution instructions.
- Teardown instructions.
