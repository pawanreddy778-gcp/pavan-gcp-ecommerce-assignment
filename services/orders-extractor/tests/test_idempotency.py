import hashlib

from extractor.api_client import APIPage
from extractor.gcs_store import GCSExtractionStore


class FakeBlob:

    def __init__(self, name, bucket):
        self.name = name
        self.bucket = bucket

    def upload_from_string(
        self,
        content,
        if_generation_match=None,
        content_type=None,
    ):
        if (
            if_generation_match == 0
            and self.name in self.bucket.objects
        ):
            from google.api_core.exceptions import PreconditionFailed
            raise PreconditionFailed("Object already exists")

        self.bucket.objects[self.name] = content

    def download_as_bytes(self, if_generation_match=None):
        return self.bucket.objects[self.name]


class FakeBucket:

    def __init__(self):
        self.objects = {}

    def blob(self, name):
        return FakeBlob(name, self)


def test_raw_page_write_is_idempotent():
    bucket = FakeBucket()

    store = GCSExtractionStore.__new__(
        GCSExtractionStore
    )

    store.bucket = bucket

    raw_body = b'{"data":[{"order_id":"ORD-1"}]}'

    page = APIPage(
        payload={
            "data": [
                {"order_id": "ORD-1"}
            ],
            "pagination": {
                "page": 1,
                "page_size": 500,
                "next_page": None,
            },
        },
        raw_body=raw_body,
        status_code=200,
        response_headers={},
        request_url="https://example.com/v1/orders",
        request_params={"page": 1},
    )

    first = store.write_raw_page(
        "orders-api/test-window",
        1,
        page,
    )

    second = store.write_raw_page(
        "orders-api/test-window",
        1,
        page,
    )

    assert first["raw_sha256"] == second["raw_sha256"]

    assert first["raw_sha256"] == hashlib.sha256(
        raw_body
    ).hexdigest()

    assert len(bucket.objects) == 2


def test_immutable_page_conflict_is_detected():
    bucket = FakeBucket()

    store = GCSExtractionStore.__new__(
        GCSExtractionStore
    )

    store.bucket = bucket

    store._upload_immutable(
        "test/page.json",
        b"original",
    )

    import pytest

    with pytest.raises(RuntimeError):
        store._upload_immutable(
            "test/page.json",
            b"different-content",
        )