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


def make_payload(next_token):
    return {"data": [{"order_id": "ORD-1"}], "next_page_token": next_token}


def fetch(client, page_token=None):
    return client.fetch_page(
        "2026-12-28T00:00:00Z",
        "2026-12-29T00:00:00Z",
        page_token=page_token,
    )


def test_first_page_sends_no_token():
    client = build_client(make_payload("abc"))
    result = fetch(client)
    params = client.session.calls[0][1]["params"]
    assert "page_token" not in params
    assert params["page_size"] == 500
    assert result.payload["next_page_token"] == "abc"


def test_next_page_sends_token():
    client = build_client(make_payload("def"))
    fetch(client, "abc")
    assert client.session.calls[0][1]["params"]["page_token"] == "abc"


def test_final_page_has_null_token():
    result = fetch(build_client(make_payload(None)), "abc")
    assert result.payload["next_page_token"] is None


def test_missing_token_field_is_rejected():
    with pytest.raises(ValueError, match="next_page_token"):
        fetch(build_client({"data": []}))


def test_repeated_token_is_rejected():
    with pytest.raises(ValueError, match="advance"):
        fetch(build_client(make_payload("abc")), "abc")