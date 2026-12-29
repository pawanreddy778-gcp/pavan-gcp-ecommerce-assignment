import os
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Settings:
    project_id: str
    orders_api_url: str
    raw_bucket: str
    api_token_secret: str
    logical_date: date
    page_size: int
    max_retries: int
    request_timeout: int
    rate_limit_rps: float
    max_pages: int

    @classmethod
    def from_env(cls):
        project_id = (
            os.getenv("GCP_PROJECT")
            or os.getenv("GOOGLE_CLOUD_PROJECT")
        )

        required = {
            "GCP_PROJECT": project_id,
            "ORDERS_API_URL": os.getenv("ORDERS_API_URL"),
            "RAW_BUCKET": os.getenv("RAW_BUCKET"),
            "ORDERS_API_TOKEN_SECRET": os.getenv(
                "ORDERS_API_TOKEN_SECRET"
            ),
            "AIRFLOW_LOGICAL_DATE": os.getenv(
                "AIRFLOW_LOGICAL_DATE"
            ),
        }

        missing = [
            key for key, value in required.items()
            if not value
        ]

        if missing:
            raise ValueError(
                f"Missing environment variables: {missing}"
            )

        settings = cls(
            project_id=project_id,
            orders_api_url=required["ORDERS_API_URL"].rstrip("/"),
            raw_bucket=required["RAW_BUCKET"],
            api_token_secret=required["ORDERS_API_TOKEN_SECRET"],
            logical_date=date.fromisoformat(
                required["AIRFLOW_LOGICAL_DATE"]
            ),
            page_size=int(os.getenv("PAGE_SIZE", "500")),
            max_retries=int(os.getenv("MAX_RETRIES", "8")),
            request_timeout=int(
                os.getenv("REQUEST_TIMEOUT_SECONDS", "45")
            ),
            rate_limit_rps=float(
                os.getenv("RATE_LIMIT_RPS", "5")
            ),
            max_pages=int(os.getenv("MAX_PAGES", "10000")),
        )

        if settings.page_size < 1:
            raise ValueError("PAGE_SIZE must be greater than zero")

        if settings.max_retries < 0:
            raise ValueError("MAX_RETRIES cannot be negative")

        if settings.request_timeout < 1:
            raise ValueError("REQUEST_TIMEOUT_SECONDS must be positive")

        if settings.rate_limit_rps <= 0:
            raise ValueError("RATE_LIMIT_RPS must be positive")

        if settings.max_pages < 1:
            raise ValueError("MAX_PAGES must be positive")

        return settings