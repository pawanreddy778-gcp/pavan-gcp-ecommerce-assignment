import json
import logging
import os
from datetime import timedelta
from pathlib import Path

from config import Settings
from generators.orders import (
    generate_order_items,
    scheduled_order_dates,
    delivery_date,
)
from generators.customers import generate_customers
from generators.products import generate_products
from generators.fx_rates import generate_fx_rates
from storage.gcs_writer import GCSWriter, temporary_file


logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(message)s",
)
logger = logging.getLogger("file-generator")


def write_json_file(data):
    output = temporary_file(".json")
    json.dump(data, output, indent=2, sort_keys=True)
    output.flush()
    output.close()
    return output.name


def publish_file(writer, settings, local_path, object_name, row_count, fmt):
    marker = writer.publish(local_path, object_name, row_count, fmt)
    logger.info(json.dumps({
        "event": "file_published",
        "run_id": settings.run_id,
        "object": object_name,
        "row_count": row_count,
        "sha256": marker["sha256"],
    }))
    Path(local_path).unlink(missing_ok=True)


def run():
    settings = Settings.from_env()
    writer = GCSWriter(settings.bucket_name, settings.project_id)

    run_prefix = (
        f"{settings.output_prefix}/"
        f"run_date={settings.data_date.isoformat()}/"
        f"run_id={settings.run_id}"
    )

    # Daily order items and corrected historical files D-1 to D-7.
    for target_date, correction in scheduled_order_dates(settings):
        if correction and not settings.correction_enabled:
            continue

        local_path, rows = generate_order_items(
            settings, target_date, correction
        )

        suffix = "corrected" if correction else "daily"
        object_name = (
            f"{run_prefix}/order_items/"
            f"data_date={target_date.isoformat()}/"
            f"{suffix}.csv"
        )

        publish_file(writer, settings, local_path, object_name, rows, "csv")

    # Daily customer full snapshot.
    local_path, rows = generate_customers(settings)
    object_name = (
        f"{run_prefix}/customers/"
        f"data_date={settings.data_date.isoformat()}/customers.csv"
    )
    publish_file(writer, settings, local_path, object_name, rows, "csv")

    # Weekly product full snapshot (Sunday only).
    if settings.data_date.weekday() == 6:
        local_path, rows = generate_products(settings)
        object_name = (
            f"{run_prefix}/products/"
            f"data_date={settings.data_date.isoformat()}/products.csv"
        )
        publish_file(writer, settings, local_path, object_name, rows, "csv")

    # Daily FX JSON.
    local_path = write_json_file(generate_fx_rates(settings))
    object_name = (
        f"{run_prefix}/fx_rates/"
        f"data_date={settings.data_date.isoformat()}/rates.json"
    )
    publish_file(writer, settings, local_path, object_name, 1, "json")

    logger.info(json.dumps({
        "event": "generation_completed",
        "run_id": settings.run_id,
        "data_date": settings.data_date.isoformat(),
        "bucket": settings.bucket_name,
    }))


if __name__ == "__main__":
    run()