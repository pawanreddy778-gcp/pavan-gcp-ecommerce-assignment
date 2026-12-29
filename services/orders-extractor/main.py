
import hashlib
import json
import logging
import os

from google.cloud import secretmanager

from config import Settings
from extractor.api_client import OrdersAPIClient
from extractor.gcs_store import GCSExtractionStore
from extractor.windows import (
    format_api_timestamp,
    get_extraction_window,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
)

logger = logging.getLogger("orders-extractor")


def log_event(event, **fields):
    logger.info(
        json.dumps(
            {"event": event, **fields},
            default=str,
        )
    )


def read_secret(project_id, secret_id):
    client = secretmanager.SecretManagerServiceClient()

    secret_name = (
        f"projects/{project_id}/secrets/"
        f"{secret_id}/versions/latest"
    )

    response = client.access_secret_version(
        request={"name": secret_name}
    )

    return response.payload.data.decode("utf-8")


def build_run_prefix(start_time, end_time):
    start_text = format_api_timestamp(start_time)
    end_text = format_api_timestamp(end_time)

    fingerprint = hashlib.sha256(
        f"{start_text}|{end_text}".encode("utf-8")
    ).hexdigest()[:20]

    return (
        f"orders-api/"
        f"updated-date={start_time.strftime('%Y-%m-%d')}/"
        f"window={fingerprint}"
    )


def build_manifest(
    logical_date,
    start_text,
    end_text,
    run_prefix,
    page_hashes,
    total_rows,
):
    checksum = hashlib.sha256(
        "".join(page_hashes).encode("utf-8")
    ).hexdigest()

    return {
        "source": "orders-api",
        "logical_date": str(logical_date),
        "updated_after": start_text,
        "updated_before": end_text,
        "page_count": len(page_hashes),
        "row_count": total_rows,
        "checksum": checksum,
        "raw_prefix": run_prefix,
        "completed": True,
    }


def run_extraction():
    settings = Settings.from_env()

    start_time, end_time = get_extraction_window(
        settings.logical_date
    )

    start_text = format_api_timestamp(start_time)
    end_text = format_api_timestamp(end_time)

    run_prefix = build_run_prefix(
        start_time,
        end_time,
    )

    checkpoint_path = f"{run_prefix}/checkpoint.json"

    api_token = read_secret(
        settings.project_id,
        settings.api_token_secret,
    )

    api_client = OrdersAPIClient(
        base_url=settings.orders_api_url,
        api_token=api_token,
        page_size=settings.page_size,
        max_retries=settings.max_retries,
        timeout=settings.request_timeout,
        rate_limit_rps=settings.rate_limit_rps,
    )

    store = GCSExtractionStore(settings.raw_bucket)

    checkpoint, checkpoint_generation = (
        store.read_checkpoint(checkpoint_path)
    )

    if checkpoint and checkpoint.get("completed"):
        manifest = build_manifest(
            checkpoint["logical_date"],
            checkpoint["updated_after"],
            checkpoint["updated_before"],
            run_prefix,
            checkpoint["page_hashes"],
            checkpoint["row_count"],
        )

        store.write_completion_marker(
            run_prefix,
            manifest,
        )

        log_event(
            "extraction_already_completed",
            run_prefix=run_prefix,
        )
        return

    if checkpoint:
        # Resume using the deployed API's page-number pagination.
        # A prior cursor checkpoint can be resumed using its
        # already-recorded sequential page number.
        next_page_number = int(
            checkpoint.get("next_page_number", 1)
        )

        total_rows = int(checkpoint.get("row_count", 0))
        page_hashes = list(checkpoint.get("page_hashes", []))

        if next_page_number < 1:
            raise RuntimeError(
                "Checkpoint contains an invalid next_page_number"
            )

        if page_hashes and next_page_number <= len(page_hashes):
            raise RuntimeError(
                "Checkpoint page number conflicts with committed pages"
            )

        log_event(
            "extraction_resuming",
            next_page_number=next_page_number,
            rows_already_saved=total_rows,
            committed_pages=len(page_hashes),
        )

    else:
        next_page_number = 1
        total_rows = 0
        page_hashes = []

    # Write the current page-number checkpoint format.
    checkpoint = {
        "logical_date": str(settings.logical_date),
        "updated_after": start_text,
        "updated_before": end_text,
        "next_page_number": next_page_number,
        "row_count": total_rows,
        "page_hashes": page_hashes,
        "completed": False,
    }

    checkpoint_generation = store.write_checkpoint(
        checkpoint_path,
        checkpoint,
        expected_generation=checkpoint_generation,
    )

    pages_processed_this_run = 0

    while True:
        if next_page_number > settings.max_pages:
            raise RuntimeError(
                "Maximum page limit exceeded"
            )

        api_page = api_client.fetch_page(
            updated_after=start_text,
            updated_before=end_text,
            page=next_page_number,
        )

        page_data = api_page.payload["data"]
        pagination = api_page.payload["pagination"]

        if pagination["page"] != next_page_number:
            raise RuntimeError(
                "API returned a page number different from the requested page"
            )

        has_more = pagination["has_more"]
        returned_next_page = pagination["next_page"]

        if has_more and returned_next_page != next_page_number + 1:
            raise RuntimeError(
                "API returned an unexpected next_page value"
            )

        if not has_more and returned_next_page is not None:
            raise RuntimeError(
                "API returned next_page although has_more is false"
            )

        metadata = store.write_raw_page(
            run_prefix=run_prefix,
            page_number=next_page_number,
            api_page=api_page,
        )

        total_rows += len(page_data)
        page_hashes.append(metadata["raw_sha256"])

        pages_processed_this_run += 1

        completed = not has_more

        log_event(
            "page_extracted",
            page_number=next_page_number,
            page_rows=len(page_data),
            total_rows=total_rows,
            has_next_page=has_more,
            raw_object=metadata["raw_object"],
        )

        checkpoint = {
            "logical_date": str(settings.logical_date),
            "updated_after": start_text,
            "updated_before": end_text,
            "next_page_number": (
                next_page_number
                if completed
                else returned_next_page
            ),
            "row_count": total_rows,
            "page_hashes": page_hashes,
            "completed": completed,
        }

        # Commit checkpoint only after the raw page is written.
        checkpoint_generation = store.write_checkpoint(
            checkpoint_path,
            checkpoint,
            expected_generation=checkpoint_generation,
        )

        kill_after_page = int(
            os.getenv("KILL_AFTER_PAGE", "0")
        )

        if (
            kill_after_page > 0
            and pages_processed_this_run >= kill_after_page
        ):
            raise RuntimeError(
                "Intentional test interruption after "
                f"{pages_processed_this_run} page(s)"
            )

        if completed:
            break

        next_page_number = returned_next_page

    manifest = build_manifest(
        settings.logical_date,
        start_text,
        end_text,
        run_prefix,
        page_hashes,
        total_rows,
    )

    store.write_completion_marker(
        run_prefix,
        manifest,
    )

    log_event(
        "extraction_completed",
        logical_date=str(settings.logical_date),
        page_count=len(page_hashes),
        row_count=total_rows,
        checksum=manifest["checksum"],
        run_prefix=run_prefix,
    )


if __name__ == "__main__":
    run_extraction()
