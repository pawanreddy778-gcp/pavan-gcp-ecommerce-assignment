import hashlib
import json

import pytest

from main import run_extraction


class FakeSettings:
    project_id = "test-project"
    orders_api_url = "https://orders.example.com"
    raw_bucket = "test-raw-bucket"
    api_token_secret = "test-secret"
    logical_date = "2026-12-28"
    page_size = 500
    max_retries = 2
    request_timeout = 10
    rate_limit_rps = 5
    max_pages = 1000

    @classmethod
    def from_env(cls):
        return cls()


class FakeSecretResponse:
    class Payload:
        data = b"test-api-token"

    payload = Payload()


class FakeSecretManager:
    def access_secret_version(self, request):
        return FakeSecretResponse()


class FakeAPIPage:
    def __init__(self, page_number):
        next_page = (
            page_number + 1
            if page_number < 75
            else None
        )

        self.payload = {
            "data": [
                {"order_id": f"ORD-{page_number:04d}"}
            ],
            "pagination": {
                "page": page_number,
                "page_size": 500,
                "returned": 1,
                "total_matching": 75,
                "has_more": next_page is not None,
                "next_page": next_page,
            },
        }

        self.raw_body = json.dumps(
            self.payload,
            sort_keys=True,
        ).encode("utf-8")

        self.status_code = 200
        self.response_headers = {}
        self.request_url = (
            "https://orders.example.com/v1/orders"
        )
        self.request_params = {
            "page": page_number,
            "page_size": 500,
        }


class FakeAPIClient:
    pages_requested = []

    def __init__(self, *args, **kwargs):
        pass

    def fetch_page(
        self,
        updated_after,
        updated_before,
        page=1,
    ):
        self.pages_requested.append(page)
        return FakeAPIPage(page)


class FakeGCSStore:
    checkpoint = None
    generation = 0
    raw_pages = {}
    completion_manifest = None

    def __init__(self, bucket_name):
        pass

    def read_checkpoint(self, checkpoint_path):
        if type(self).checkpoint is None:
            return None, None

        return (
            json.loads(json.dumps(type(self).checkpoint)),
            type(self).generation,
        )

    def write_checkpoint(
        self,
        checkpoint_path,
        checkpoint,
        expected_generation=None,
    ):
        current_checkpoint = type(self).checkpoint
        current_generation = type(self).generation

        if current_checkpoint is None:
            if expected_generation is not None:
                raise AssertionError(
                    "Unexpected initial checkpoint generation"
                )
        elif expected_generation != current_generation:
            raise AssertionError(
                "Checkpoint generation mismatch"
            )

        type(self).checkpoint = json.loads(
            json.dumps(checkpoint)
        )

        type(self).generation += 1

        return type(self).generation

    def write_raw_page(
        self,
        run_prefix,
        page_number,
        api_page,
    ):
        object_name = (
            f"{run_prefix}/pages/"
            f"page-{page_number:08d}.json"
        )

        raw_hash = hashlib.sha256(
            api_page.raw_body
        ).hexdigest()

        existing_hash = type(self).raw_pages.get(
            object_name
        )

        if existing_hash is not None:
            if existing_hash != raw_hash:
                raise AssertionError(
                    f"Conflicting raw page: {object_name}"
                )
        else:
            type(self).raw_pages[object_name] = raw_hash

        return {
            "raw_object": object_name,
            "raw_sha256": raw_hash,
        }

    def write_completion_marker(
        self,
        run_prefix,
        manifest,
    ):
        type(self).completion_manifest = json.loads(
            json.dumps(manifest)
        )


@pytest.fixture(autouse=True)
def reset_fake_state(monkeypatch):
    FakeGCSStore.checkpoint = None
    FakeGCSStore.generation = 0
    FakeGCSStore.raw_pages = {}
    FakeGCSStore.completion_manifest = None
    FakeAPIClient.pages_requested = []

    monkeypatch.setattr(
        "main.Settings",
        FakeSettings,
    )

    monkeypatch.setattr(
        "main.secretmanager.SecretManagerServiceClient",
        FakeSecretManager,
    )

    monkeypatch.setattr(
        "main.OrdersAPIClient",
        FakeAPIClient,
    )

    monkeypatch.setattr(
        "main.GCSExtractionStore",
        FakeGCSStore,
    )

    monkeypatch.delenv(
        "KILL_AFTER_PAGE",
        raising=False,
    )


def test_resume_after_interruption_at_page_50(monkeypatch):
    monkeypatch.setenv("KILL_AFTER_PAGE", "50")

    with pytest.raises(
        RuntimeError,
        match="Intentional test interruption",
    ):
        run_extraction()

    assert FakeAPIClient.pages_requested == list(
        range(1, 51)
    )

    assert len(FakeGCSStore.raw_pages) == 50

    checkpoint = FakeGCSStore.checkpoint

    assert checkpoint["completed"] is False
    assert checkpoint["next_page_number"] == 51
    assert checkpoint["row_count"] == 50
    assert len(checkpoint["page_hashes"]) == 50

    monkeypatch.delenv(
        "KILL_AFTER_PAGE",
        raising=False,
    )

    FakeAPIClient.pages_requested = []

    run_extraction()

    assert FakeAPIClient.pages_requested == list(
        range(51, 76)
    )

    assert len(FakeGCSStore.raw_pages) == 75

    checkpoint = FakeGCSStore.checkpoint

    assert checkpoint["completed"] is True
    assert checkpoint["next_page_number"] == 75
    assert checkpoint["row_count"] == 75
    assert len(checkpoint["page_hashes"]) == 75

    manifest = FakeGCSStore.completion_manifest

    assert manifest is not None
    assert manifest["completed"] is True
    assert manifest["page_count"] == 75
    assert manifest["row_count"] == 75


def test_completed_checkpoint_does_not_fetch_again():
    FakeGCSStore.checkpoint = {
        "logical_date": "2026-12-28",
        "updated_after": "2026-12-28T00:00:00Z",
        "updated_before": "2026-12-29T00:00:00Z",
        "next_page_number": 75,
        "row_count": 75,
        "page_hashes": [
            hashlib.sha256(
                f"page-{i}".encode()
            ).hexdigest()
            for i in range(75)
        ],
        "completed": True,
    }

    FakeGCSStore.generation = 1

    run_extraction()

    assert FakeAPIClient.pages_requested == []

    manifest = FakeGCSStore.completion_manifest

    assert manifest is not None
    assert manifest["completed"] is True
    assert manifest["page_count"] == 75
    assert manifest["row_count"] == 75