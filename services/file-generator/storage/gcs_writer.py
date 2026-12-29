import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from google.cloud import storage


class GCSWriter:
    """Uploads complete objects and publishes a success marker afterwards."""

    def __init__(self, bucket_name: str, project_id: str = ""):
        self.client = storage.Client(project=project_id or None)
        self.bucket = self.client.bucket(bucket_name)

    def published(self, object_name: str) -> bool:
        return self.bucket.blob(object_name + "._SUCCESS").exists()

    @staticmethod
    def sha256_file(path: str) -> str:
        digest = hashlib.sha256()
        with open(path, "rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def publish(self, local_path: str, object_name: str, row_count: int,
                file_format: str) -> dict:
        checksum = self.sha256_file(local_path)
        blob = self.bucket.blob(object_name)

        # A GCS object becomes visible only after its upload finalizes. An
        # object without a marker is a failed attempt and is safe to replace.
        blob.upload_from_filename(
            local_path,
            content_type="application/json" if file_format == "json" else "text/csv",
            checksum="auto",
        )

        marker = {
            "object": object_name,
            "generation": str(blob.generation),
            "row_count": row_count,
            "sha256": checksum,
            "file_format": file_format,
            "published_at": datetime.now(timezone.utc).isoformat(),
        }

        marker_blob = self.bucket.blob(object_name + "._SUCCESS")
        marker_blob.upload_from_string(
            json.dumps(marker, indent=2),
            content_type="application/json",
            if_generation_match=0,
        )
        return marker


def temporary_file(suffix: str):
    handle = tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline="",
        suffix=suffix,
        delete=False,
    )
    return handle
