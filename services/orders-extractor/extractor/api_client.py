import email.utils
import random
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import requests
from google.auth.transport.requests import Request
from google.oauth2 import id_token

from extractor.rate_limiter import RateLimiter


RETRYABLE_STATUS_CODES = {408, 425, 429, 500, 502, 503, 504}


@dataclass
class APIPage:
    payload: Dict[str, Any]
    raw_body: bytes
    status_code: int
    response_headers: Dict[str, str]
    request_url: str
    request_params: Dict[str, Any]


class OrdersAPIClient:
    def __init__(
        self,
        base_url,
        api_token,
        page_size=500,
        max_retries=8,
        timeout=45,
        rate_limit_rps=5,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_token = api_token
        self.page_size = page_size
        self.max_retries = max_retries
        self.timeout = timeout
        self.session = requests.Session()
        self.rate_limiter = RateLimiter(
            requests_per_second=rate_limit_rps
        )
        self.identity_token = id_token.fetch_id_token(
            Request(), self.base_url
        )

    def _headers(self):
        return {
            "Authorization": f"Bearer {self.api_token}",
            "X-Serverless-Authorization": (
                f"Bearer {self.identity_token}"
            ),
            "Accept": "application/json",
        }

    @staticmethod
    def _retry_after_seconds(value):
        if not value:
            return None
        try:
            return max(0.0, float(value))
        except (TypeError, ValueError):
            pass
        try:
            retry_time = email.utils.parsedate_to_datetime(value)
            if retry_time.tzinfo is None:
                retry_time = retry_time.replace(tzinfo=timezone.utc)
            return max(
                0.0,
                (retry_time - datetime.now(timezone.utc)).total_seconds(),
            )
        except (TypeError, ValueError, OverflowError):
            return None

    @staticmethod
    def _backoff_seconds(attempt):
        return random.uniform(0.5, min(60.0, 2 ** attempt))

    def fetch_page(
        self,
        updated_after,
        updated_before,
        page_token: Optional[str] = None,
    ):
        url = f"{self.base_url}/v1/orders"
        params = {
            "updated_after": updated_after,
            "updated_before": updated_before,
            "page_size": self.page_size,
        }
        if page_token:
            params["page_token"] = page_token

        for attempt in range(self.max_retries + 1):
            self.rate_limiter.wait()

            try:
                response = self.session.get(
                    url,
                    params=params,
                    headers=self._headers(),
                    timeout=self.timeout,
                )
            except requests.RequestException:
                if attempt >= self.max_retries:
                    raise
                time.sleep(self._backoff_seconds(attempt))
                continue

            if response.status_code in RETRYABLE_STATUS_CODES:
                if attempt >= self.max_retries:
                    response.raise_for_status()

                retry_after = self._retry_after_seconds(
                    response.headers.get("Retry-After")
                )
                time.sleep(
                    retry_after
                    if retry_after is not None
                    else self._backoff_seconds(attempt)
                )
                continue

            response.raise_for_status()

            try:
                payload = response.json()
            except ValueError as exc:
                raise ValueError(
                    "Orders API returned invalid JSON"
                ) from exc

            if not isinstance(payload, dict):
                raise ValueError(
                    "Orders API response must be a JSON object"
                )

            if not isinstance(payload.get("data"), list):
                raise ValueError(
                    "Orders API response is missing data array"
                )

            if "next_page_token" not in payload:
                raise ValueError(
                    "Orders API response is missing next_page_token"
                )

            next_token = payload["next_page_token"]
            if next_token is not None:
                if not isinstance(next_token, str) or not next_token:
                    raise ValueError("Invalid next_page_token")
                if next_token == page_token:
                    raise ValueError("next_page_token did not advance")

            return APIPage(
                payload=payload,
                raw_body=response.content,
                status_code=response.status_code,
                response_headers=dict(response.headers),
                request_url=response.url,
                request_params=params,
            )

        raise RuntimeError(
            "Unable to fetch Orders API page after retries"
        )