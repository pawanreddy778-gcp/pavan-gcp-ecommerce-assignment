import os

os.environ["ORDERS_API_TOKEN"] = "test-token"
os.environ["CHAOS_ENABLED"] = "false"

from fastapi.testclient import TestClient

from main import (
    app,
    encode_page_token,
    decode_page_token
)

from datetime import datetime, timezone

client = TestClient(app)

HEADERS = {
    "Authorization": "Bearer test-token"
}


def test_health():

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_authentication_required():

    response = client.get(
        "/v1/orders",
        params={
            "updated_after": "2026-12-01T00:00:00Z",
            "updated_before": "2026-12-02T00:00:00Z"
        }
    )

    assert response.status_code == 401


def test_orders_contract():

    response = client.get(
        "/v1/orders",
        params={
            "updated_after": "2026-12-01T00:00:00Z",
            "updated_before": "2026-12-02T00:00:00Z",
            "page_size": 100
        },
        headers=HEADERS
    )

    assert response.status_code == 200

    body = response.json()

    assert "data" in body
    assert "next_page_token" in body

    if body["data"]:

        order = body["data"][0]

        assert order["order_status"] in {
            "placed",
            "completed",
            "cancelled",
            "refunded"
        }

        assert order["currency"] in {
            "USD",
            "EUR",
            "GBP",
            "INR"
        }


def test_page_token_validation():

    fingerprint = "test-query"

    token = encode_page_token(
        100,
        fingerprint
    )

    assert decode_page_token(
        token,
        fingerprint
    ) == 100


def test_invalid_page_token():

    fingerprint = "query-one"

    token = encode_page_token(
        100,
        fingerprint
    )

    try:
        decode_page_token(
            token,
            "query-two"
        )
        assert False

    except Exception:
        assert True


def test_invalid_timestamp():

    response = client.get(
        "/v1/orders",
        params={
            "updated_after": "invalid",
            "updated_before": "2026-12-02T00:00:00Z"
        },
        headers=HEADERS
    )

    assert response.status_code == 422