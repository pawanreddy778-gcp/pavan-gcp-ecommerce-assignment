import hashlib
import json
from datetime import datetime, timezone

from google.api_core.exceptions import PreconditionFailed
from google.cloud import storage


class GCSExtractionStore:

    def __init__(self, bucket_name):
        self.client = storage.Client()
        self.bucket = self.client.bucket(bucket_name)

    @staticmethod
    def _json_bytes(data):
        return json.dumps(
            data,
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")

    def _upload_immutable(self, object_name, content):
        blob = self.bucket.blob(object_name)

        try:
            blob.upload_from_string(
                content,
                if_generation_match=0,
            )
        except PreconditionFailed:
            existing = self.bucket.blob(object_name)
            existing_content = existing.download_as_bytes()

            if existing_content != content:
                raise RuntimeError(
                    f"Immutable GCS object conflict: {object_name}"
                )

    def write_raw_page(
        self,
        run_prefix,
        page_number,
        api_page,
    ):
        page_path = (
            f"{run_prefix}/pages/page-{page_number:08d}.json"
        )

        metadata_path = (
            f"{run_prefix}/metadata/page-{page_number:08d}.json"
        )

        self._upload_immutable(
            page_path,
            api_page.raw_body,
        )

        metadata = {
            "page_number": page_number,
            "status_code": api_page.status_code,
            "request_url": api_page.request_url,
            "request_params": api_page.request_params,
            "response_headers": api_page.response_headers,
            "raw_object": page_path,
            "raw_sha256": hashlib.sha256(
                api_page.raw_body
            ).hexdigest(),
            "record_count": len(
                api_page.payload.get("data", [])
            ),
        }

        self._upload_immutable(
            metadata_path,
            self._json_bytes(metadata),
        )

        return metadata

    def read_checkpoint(self, checkpoint_path):
        blob = self.bucket.blob(checkpoint_path)

        if not blob.exists():
            return None, None

        blob.reload()

        generation = int(blob.generation)

        content = blob.download_as_bytes(
            if_generation_match=generation
        )

        return json.loads(content), generation

    def write_checkpoint(
        self,
        checkpoint_path,
        checkpoint,
        expected_generation,
    ):
        blob = self.bucket.blob(checkpoint_path)

        generation_condition = (
            0
            if expected_generation is None
            else expected_generation
        )

        blob.upload_from_string(
            self._json_bytes(checkpoint),
            content_type="application/json",
            if_generation_match=generation_condition,
        )

        blob.reload()

        return int(blob.generation)

    def write_completion_marker(
        self,
        run_prefix,
        manifest,
    ):
        manifest_path = f"{run_prefix}/manifest.json"
        success_path = f"{run_prefix}/_SUCCESS"

        manifest_bytes = self._json_bytes(manifest)

        self._upload_immutable(
            manifest_path,
            manifest_bytes,
        )

        success_content = self._json_bytes({
            "status": "SUCCESS",
            "manifest": manifest_path,
            "row_count": manifest["row_count"],
            "checksum": manifest["checksum"],
            "completed_at": datetime.now(
                timezone.utc
            ).isoformat(),
        })

        self._upload_immutable(
            success_path,
            success_content,
        )