import pytest

from extractor.api_client import OrdersAPIClient


class FakeResponse:
    def __init__(self, payload, status_code=200, headers=None):
        import json

        self._payload = payload
        self.status_code = status_code
        self.headers = headers or {}
        self.content = json.dumps(payload).encode("utf-8")
        self.url = "https://example.test/v1/orders"

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(f"HTTP {self.status_code}")


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.response


def build_client(payload):
    client = OrdersAPIClient.__new__(OrdersAPIClient)
    client.base_url = "https://example.test"
    client.api_token = "test-token"
    client.page_size = 500
    client.max_retries = 0
    client.timeout = 10
    client.identity_token = "test-identity-token"
    client.session = FakeSession(FakeResponse(payload))

    class NoWait:
        def wait(self):
            pass

    client.rate_limiter = NoWait()
    return client


def make_payload(page, next_page, has_more, total_matching=1000):
    return {
        "data": [{"order_id": f"ORD-{page}"}],
        "pagination": {
            "page": page,
            "page_size": 500,
            "returned": 1,
            "total_matching": total_matching,
            "has_more": has_more,
            "next_page": next_page,
        },
    }


def test_first_page_uses_page_number_one():
    client = build_client(
        make_payload(1, 2, True)
    )

    result = client.fetch_page(
        "2026-12-28T00:00:00Z",
        "2026-12-29T00:00:00Z",
        page=1,
    )

    params = client.session.calls[0][1]["params"]

    assert params["page"] == 1
    assert params["page_size"] == 500
    assert "page_token" not in params
    assert result.payload["pagination"]["next_page"] == 2


def test_next_page_sends_page_number():
    client = build_client(
        make_payload(2, 3, True)
    )

    client.fetch_page(
        "2026-12-28T00:00:00Z",
        "2026-12-29T00:00:00Z",
        page=2,
    )

    params = client.session.calls[0][1]["params"]

    assert params["page"] == 2
    assert "page_token" not in params


def test_final_page_has_null_next_page():
    client = build_client(
        make_payload(3, None, False, total_matching=3)
    )

    result = client.fetch_page(
        "2026-12-28T00:00:00Z",
        "2026-12-29T00:00:00Z",
        page=3,
    )

    pagination = result.payload["pagination"]

    assert pagination["has_more"] is False
    assert pagination["next_page"] is None


def test_missing_pagination_is_rejected():
    client = build_client({
        "data": [],
    })

    with pytest.raises(ValueError, match="pagination"):
        client.fetch_page(
            "2026-12-28T00:00:00Z",
            "2026-12-29T00:00:00Z",
            page=1,
        )


def test_non_integer_next_page_is_rejected():
    client = build_client({
        "data": [],
        "pagination": {
            "page": 1,
            "page_size": 500,
            "returned": 0,
            "total_matching": 0,
            "has_more": True,
            "next_page": "page-2",
        },
    })

    with pytest.raises(ValueError):
        client.fetch_page(
            "2026-12-28T00:00:00Z",
            "2026-12-29T00:00:00Z",
            page=1,
        )