import hashlib
import hmac
import os
import random
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import FastAPI, Header, HTTPException, Query
from faker import Faker
from pydantic import BaseModel, Field


# -------------------------------------------------------------------
# Configuration
# -------------------------------------------------------------------

APP_NAME = "ecommerce-orders-api"
API_TOKEN = os.getenv("ORDERS_API_TOKEN", "")
ORDER_COUNT = int(os.getenv("ORDER_COUNT", "1000000"))
DATASET_DAYS = int(os.getenv("DATASET_DAYS", "60"))
DEFAULT_PAGE_SIZE = 100
MAX_PAGE_SIZE = 1000

fake = Faker()
app = FastAPI(
    title="E-commerce Orders API",
    description="Synthetic e-commerce orders source API",
    version="1.0.0",
)


# -------------------------------------------------------------------
# Authentication
# -------------------------------------------------------------------

def authenticate(
    authorization: Optional[str] = Header(default=None, alias="Authorization")
) -> str:
    if not API_TOKEN:
        raise HTTPException(
            status_code=503,
            detail="ORDERS_API_TOKEN is not configured",
        )

    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Missing bearer token",
        )

    scheme, separator, supplied_token = authorization.partition(" ")

    if (
        not separator
        or scheme.lower() != "bearer"
        or not supplied_token.strip()
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid authorization header",
        )

    supplied_token = supplied_token.strip()

    if not hmac.compare_digest(supplied_token, API_TOKEN):
        raise HTTPException(
            status_code=401,
            detail="Invalid bearer token",
        )

    return hashlib.sha256(
        supplied_token.encode("utf-8")
    ).hexdigest()[:16]


# -------------------------------------------------------------------
# Models
# -------------------------------------------------------------------

class OrderStatusUpdate(BaseModel):
    status: str = Field(
        ...,
        pattern="^(placed|completed|cancelled|refunded)$",
    )


# -------------------------------------------------------------------
# Synthetic data generation
# -------------------------------------------------------------------

STATUSES = [
    "placed",
    "completed",
    "cancelled",
    "refunded",
]

CURRENCIES = ["USD", "EUR", "GBP", "INR"]

REGIONS = [
    "North America",
    "Europe",
    "Asia Pacific",
    "South America",
]

PRODUCT_IDS = [f"PROD-{i:05d}" for i in range(1, 5001)]


def deterministic_rng(order_number: int) -> random.Random:
    return random.Random(order_number)


def generate_order(order_number: int) -> dict:
    """
    Generate one deterministic synthetic order.

    The same order number always produces the same order.
    This makes pagination and retries reproducible.
    """

    rng = deterministic_rng(order_number)

    now = datetime.now(timezone.utc)
    start_date = now - timedelta(days=DATASET_DAYS)

    created_offset = rng.randint(
        0,
        max(1, DATASET_DAYS * 24 * 60 - 1),
    )

    created_at = start_date + timedelta(minutes=created_offset)

    update_delay_days = rng.randint(0, 30)
    updated_at = created_at + timedelta(
        days=update_delay_days,
        minutes=rng.randint(0, 1439),
    )

    if updated_at > now:
        updated_at = now

    # Approximately 5% of orders come from a heavily skewed customer.
    if rng.random() < 0.05:
        customer_number = 1
    else:
        customer_number = rng.randint(2, 200000)

    fake.seed_instance(order_number)

    item_count = rng.randint(1, 5)
    items = []

    for item_number in range(1, item_count + 1):
        quantity = rng.randint(1, 4)
        unit_price = round(rng.uniform(5, 500), 2)

        items.append(
            {
                "item_id": f"ITEM-{order_number}-{item_number}",
                "product_id": rng.choice(PRODUCT_IDS),
                "quantity": quantity,
                "unit_price": unit_price,
                "line_total": round(quantity * unit_price, 2),
            }
        )

    order_total = round(
        sum(item["line_total"] for item in items),
        2,
    )

    return {
        "order_id": f"ORD-{order_number:010d}",
        "customer_id": f"CUST-{customer_number:08d}",
        "customer_name": fake.name(),
        "customer_email": fake.email(),
        "region": rng.choice(REGIONS),
        "currency": rng.choice(CURRENCIES),
        "status": rng.choices(
            STATUSES,
            weights=[20, 65, 10, 5],
            k=1,
        )[0],
        "order_total": order_total,
        "items": items,
        "created_at": created_at.isoformat(),
        "updated_at": updated_at.isoformat(),
    }


# -------------------------------------------------------------------
# Date parsing
# -------------------------------------------------------------------

def parse_datetime(value: Optional[str], parameter_name: str):
    if value is None:
        return None

    try:
        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

        return parsed.astimezone(timezone.utc)

    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid {parameter_name}. Use ISO-8601 format.",
        )


# -------------------------------------------------------------------
# Health endpoint
# -------------------------------------------------------------------

@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": APP_NAME,
    }


# -------------------------------------------------------------------
# API information
# -------------------------------------------------------------------

@app.get("/")
def root():
    return {
        "service": APP_NAME,
        "version": "1.0.0",
        "documentation": "/docs",
        "health": "/health",
        "orders_endpoint": "/v1/orders",
    }


# -------------------------------------------------------------------
# List orders with incremental date filters and pagination
# -------------------------------------------------------------------

@app.get("/v1/orders")
def get_orders(
    updated_after: Optional[str] = Query(default=None),
    updated_before: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(
        default=DEFAULT_PAGE_SIZE,
        ge=1,
        le=MAX_PAGE_SIZE,
    ),
    customer_id: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    authorization: Optional[str] = Header(
        default=None,
        alias="Authorization",
    ),
):
    authenticate(authorization)

    after = parse_datetime(updated_after, "updated_after")
    before = parse_datetime(updated_before, "updated_before")

    if after and before and after >= before:
        raise HTTPException(
            status_code=400,
            detail="updated_after must be earlier than updated_before",
        )

    if status and status not in STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported status. Allowed values: {STATUSES}",
        )

    offset = (page - 1) * page_size
    matching_orders = []
    matched_count = 0

    # Generate records deterministically and select the requested page.
    # No million-row dataset is held in application memory.
    for order_number in range(1, ORDER_COUNT + 1):
        order = generate_order(order_number)

        order_updated_at = datetime.fromisoformat(
            order["updated_at"]
        )

        if after and order_updated_at <= after:
            continue

        if before and order_updated_at > before:
            continue

        if customer_id and order["customer_id"] != customer_id:
            continue

        if status and order["status"] != status:
            continue

        if matched_count >= offset and len(matching_orders) < page_size:
            matching_orders.append(order)

        matched_count += 1

    has_more = matched_count > offset + len(matching_orders)

    return {
        "data": matching_orders,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "returned": len(matching_orders),
            "total_matching": matched_count,
            "has_more": has_more,
            "next_page": page + 1 if has_more else None,
        },
        "filters": {
            "updated_after": updated_after,
            "updated_before": updated_before,
            "customer_id": customer_id,
            "status": status,
        },
    }


# -------------------------------------------------------------------
# Retrieve one order
# -------------------------------------------------------------------

@app.get("/v1/orders/{order_id}")
def get_order(
    order_id: str,
    authorization: Optional[str] = Header(
        default=None,
        alias="Authorization",
    ),
):
    authenticate(authorization)

    try:
        order_number = int(order_id.replace("ORD-", ""))
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid order ID",
        )

    if order_number < 1 or order_number > ORDER_COUNT:
        raise HTTPException(
            status_code=404,
            detail="Order not found",
        )

    return generate_order(order_number)


# -------------------------------------------------------------------
# Metrics endpoint
# -------------------------------------------------------------------

@app.get("/metrics")
def metrics(
    authorization: Optional[str] = Header(
        default=None,
        alias="Authorization",
    ),
):
    authenticate(authorization)

    return {
        "service": APP_NAME,
        "synthetic_order_count": ORDER_COUNT,
        "dataset_window_days": DATASET_DAYS,
        "supported_statuses": STATUSES,
        "supported_currencies": CURRENCIES,
    }
