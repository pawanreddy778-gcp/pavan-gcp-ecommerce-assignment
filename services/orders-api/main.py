import asyncio
import base64
import hashlib
import json
import logging
import os
import random
import time
from datetime import date, datetime, time as dtime, timedelta, timezone
from typing import Optional

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(message)s"
)
logger = logging.getLogger("orders-api")

APP_NAME = "ecommerce-orders-api"
API_TOKEN = os.getenv("ORDERS_API_TOKEN", "")

DATASET_ORDERS = int(os.getenv("DATASET_ORDERS", "1500000"))
DATASET_DAYS = int(os.getenv("DATASET_DAYS", "90"))
# Fixed anchor: an order keeps the same ID and timestamps on every day.
DATASET_START = date.fromisoformat(os.getenv("DATASET_START", "2026-10-25"))

PAGE_SIZE_DEFAULT = int(os.getenv("PAGE_SIZE_DEFAULT", "500"))
PAGE_SIZE_MAX = int(os.getenv("PAGE_SIZE_MAX", "500"))

RATE_LIMIT_RPS = int(os.getenv("RATE_LIMIT_RPS", "5"))

CHAOS_ENABLED = os.getenv("CHAOS_ENABLED", "true").lower() == "true"
CHAOS_SEED = int(os.getenv("CHAOS_SEED", "20261228"))

CHAOS_429_RATE = float(os.getenv("CHAOS_429_RATE", "0.10"))
CHAOS_5XX_RATE = float(os.getenv("CHAOS_5XX_RATE", "0.03"))
CHAOS_SLOW_RATE = float(os.getenv("CHAOS_SLOW_RATE", "0.001"))
CHAOS_DUPLICATE_RATE = float(os.getenv("CHAOS_DUPLICATE_RATE", "0.01"))

CHAOS_SLOW_SECONDS = float(os.getenv("CHAOS_SLOW_SECONDS", "31"))
MARKETPLACE_SHARE = float(os.getenv("MARKETPLACE_SHARE", "0.05"))

app = FastAPI(
    title="E-commerce Orders API",
    version="1.0.0",
    description="Synthetic upstream Orders API for the GCP e-commerce platform."
)

_request_times = {}
_attempts = {}


def log_event(event: str, **fields):
    logger.info(json.dumps({
        "service": APP_NAME,
        "event": event,
        **fields
    }, default=str))


def authenticate(authorization: Optional[str]):
    if not API_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="ORDERS_API_TOKEN is not configured"
        )

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Missing bearer token"
        )

    supplied = authorization.removeprefix("Bearer ").strip()

    if not hashlib.sha256(supplied.encode()).digest() == hashlib.sha256(API_TOKEN.encode()).digest():
        raise HTTPException(
            status_code=401,
            detail="Invalid bearer token"
        )

    return hashlib.sha256(supplied.encode()).hexdigest()[:16]


def enforce_rate_limit(token_fingerprint: str):
    now = time.monotonic()

    recent = [
        timestamp
        for timestamp in _request_times.get(token_fingerprint, [])
        if now - timestamp < 1.0
    ]

    if len(recent) >= RATE_LIMIT_RPS:
        _request_times[token_fingerprint] = recent

        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={"Retry-After": "1"}
        )

    recent.append(now)
    _request_times[token_fingerprint] = recent


def chaos_trigger(probability: float, request_id: str, kind: str) -> bool:
    value = int(
        hashlib.sha256(
            f"{CHAOS_SEED}:{request_id}:{kind}".encode()
        ).hexdigest()[:12],
        16
    )

    return value / float(0xFFFFFFFFFFFF) < probability


def parse_timestamp(value: str, field: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if parsed.tzinfo is None:
            raise ValueError("Timezone required")

        return parsed.astimezone(timezone.utc)

    except Exception as exc:
        raise HTTPException(
            status_code=422,
            detail=f"{field} must be an ISO-8601 timestamp with timezone"
        ) from exc


def generate_order(global_index: int, updated_day: date) -> dict:
    rng = random.Random(global_index + CHAOS_SEED)

    updated_seconds = (global_index * 7919) % 86400

    updated_at = (
        datetime.combine(
            updated_day,
            dtime.min,
            tzinfo=timezone.utc
        )
        + timedelta(seconds=updated_seconds)
    )

    age_days = (global_index * 17) % 31

    created_at = updated_at - timedelta(
        days=age_days,
        seconds=(global_index * 37) % 86400
    )

    marketplace_threshold = int(20 * MARKETPLACE_SHARE)

    if global_index % 20 < marketplace_threshold:
        customer_id = "CUST-00000001"
    else:
        customer_id = f"CUST-{2 + (global_index * 104729) % 199999:08d}"

    statuses = [
        "placed",
        "completed",
        "cancelled",
        "refunded"
    ]

    currencies = [
        "USD",
        "EUR",
        "GBP",
        "INR"
    ]

    return {
        "order_id": f"ORD-{global_index + 1:010d}",
        "customer_id": customer_id,
        "order_status": statuses[(global_index // 7) % 4],
        "order_total": round(15 + rng.random() * 1985, 2),
        "currency": currencies[(global_index // 13) % 4],
        "created_at": created_at.isoformat().replace("+00:00", "Z"),
        "updated_at": updated_at.isoformat().replace("+00:00", "Z")
    }


def build_orders_window(
    updated_after: datetime,
    updated_before: datetime
) -> list:

    if updated_before <= updated_after:
        raise HTTPException(
            status_code=422,
            detail="updated_before must be later than updated_after"
        )

    # Orders dated later than "now" stay hidden, so new ones keep appearing.
    visible_until = min(updated_before, datetime.now(timezone.utc))

    first_day = max(DATASET_START, updated_after.date())
    last_day = min(
        DATASET_START + timedelta(days=DATASET_DAYS - 1),
        visible_until.date()
    )

    per_day = (
        DATASET_ORDERS + DATASET_DAYS - 1
    ) // DATASET_DAYS

    rows = []

    day = first_day

    while day <= last_day:

        day_offset = (day - DATASET_START).days

        for local_index in range(per_day):

            global_index = (
                day_offset * per_day + local_index
            )

            if global_index >= DATASET_ORDERS:
                break

            order = generate_order(global_index, day)

            updated = datetime.fromisoformat(
                order["updated_at"].replace("Z", "+00:00")
            )

            if updated_after < updated <= visible_until:
                rows.append(order)

        day += timedelta(days=1)

    rows.sort(
        key=lambda row: (
            row["updated_at"],
            row["order_id"]
        )
    )

    return rows


def query_fingerprint(
    updated_after: datetime,
    updated_before: datetime,
    page_size: int
) -> str:

    raw = (
        f"{updated_after.isoformat()}|"
        f"{updated_before.isoformat()}|"
        f"{page_size}"
    )

    return hashlib.sha256(
        raw.encode()
    ).hexdigest()[:20]


def encode_page_token(offset: int, fingerprint: str) -> str:

    payload = json.dumps({
        "offset": offset,
        "query": fingerprint
    }, separators=(",", ":")).encode()

    return base64.urlsafe_b64encode(
        payload
    ).decode().rstrip("=")


def decode_page_token(token: str, fingerprint: str) -> int:

    try:
        padded = token + "=" * (-len(token) % 4)

        payload = json.loads(
            base64.urlsafe_b64decode(padded.encode())
        )

        if payload.get("query") != fingerprint:
            raise ValueError("Token belongs to another query")

        offset = int(payload["offset"])

        if offset < 0:
            raise ValueError("Invalid offset")

        return offset

    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid page_token"
        ) from exc


@app.middleware("http")
async def request_logging(request: Request, call_next):

    request_id = request.headers.get("x-request-id") or hashlib.md5(
        f"{time.time_ns()}:{request.url.path}".encode()
    ).hexdigest()[:16]

    started = time.time()

    response = await call_next(request)

    response.headers["X-Request-ID"] = request_id

    log_event(
        "http_request",
        request_id=request_id,
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        latency_ms=round((time.time() - started) * 1000, 2)
    )

    return response


@app.get("/health")
@app.get("/healthz")
def health():

    return {
        "status": "healthy",
        "service": APP_NAME
    }


@app.get("/v1/orders")
async def list_orders(
    request: Request,
    response: Response,
    updated_after: str = Query(...),
    updated_before: str = Query(...),
    page_size: int = Query(
        PAGE_SIZE_DEFAULT,
        ge=1,
        le=PAGE_SIZE_MAX
    ),
    page_token: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None)
):

    token_fingerprint = authenticate(authorization)

    enforce_rate_limit(token_fingerprint)

    after = parse_timestamp(
        updated_after,
        "updated_after"
    )

    before = parse_timestamp(
        updated_before,
        "updated_before"
    )

    request_id = request.headers.get("x-request-id") or hashlib.sha256(
        f"{after.isoformat()}:{before.isoformat()}:{page_token or 'first'}".encode()
    ).hexdigest()[:16]

    if CHAOS_ENABLED:

        # Count attempts so that a retry gets a new, still seeded, outcome.
        attempt = _attempts.get(request_id, 0)
        _attempts[request_id] = attempt + 1
        attempt_id = f"{request_id}:{attempt}"

        if chaos_trigger(
            CHAOS_429_RATE,
            attempt_id,
            "429"
        ):
            raise HTTPException(
                status_code=429,
                detail="Simulated rate limit",
                headers={"Retry-After": "2"}
            )

        if chaos_trigger(
            CHAOS_5XX_RATE,
            attempt_id,
            "5xx"
        ):
            raise HTTPException(
                status_code=503,
                detail="Simulated upstream unavailable",
                headers={"Retry-After": "3"}
            )

        if chaos_trigger(
            CHAOS_SLOW_RATE,
            attempt_id,
            "slow"
        ):
            await asyncio.sleep(CHAOS_SLOW_SECONDS)

    rows = build_orders_window(after, before)

    fingerprint = query_fingerprint(
        after,
        before,
        page_size
    )

    offset = (
        decode_page_token(page_token, fingerprint)
        if page_token else 0
    )

    page = rows[offset:offset + page_size]

    if (
        page
        and CHAOS_ENABLED
        and chaos_trigger(
            CHAOS_DUPLICATE_RATE,
            request_id,
            "duplicate"
        )
    ):
        page.append(page[-1].copy())

    next_offset = offset + page_size

    next_token = (
        encode_page_token(next_offset, fingerprint)
        if next_offset < len(rows)
        else None
    )

    response.headers["Cache-Control"] = "no-store"

    log_event(
        "orders_page_returned",
        request_id=request_id,
        offset=offset,
        returned_rows=len(page),
        total_matching_rows=len(rows)
    )

    return {
        "data": page,
        "next_page_token": next_token
    }


@app.get("/v1/chaos")
def chaos_configuration(
    authorization: Optional[str] = Header(None)
):

    authenticate(authorization)

    return {
        "enabled": CHAOS_ENABLED,
        "seed": CHAOS_SEED,
        "http_429_rate": CHAOS_429_RATE,
        "http_5xx_rate": CHAOS_5XX_RATE,
        "slow_response_rate": CHAOS_SLOW_RATE,
        "duplicate_record_rate": CHAOS_DUPLICATE_RATE,
        "rate_limit_requests_per_second": RATE_LIMIT_RPS
    }