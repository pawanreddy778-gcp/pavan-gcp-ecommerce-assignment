import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import Settings
from generators.customers import generate_customers
from generators.fx_rates import generate_fx_rates
from generators.orders import due_time, generate_order_items
from generators.products import generate_products
from storage.gcs_writer import GCSWriter, temporary_file

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(message)s")
logger = logging.getLogger("file-generator")


def log(event, **fields):
    logger.info(json.dumps({"event": event, **fields}))


def publish(writer, object_name, build, fmt):
    """Skip files already published, so reruns are safe."""
    if writer.published(object_name):
        log("file_already_published", object=object_name)
        return
    local_path, rows = build()
    marker = writer.publish(local_path, object_name, rows, fmt)
    Path(local_path).unlink(missing_ok=True)
    log("file_published", object=object_name, row_count=rows, sha256=marker["sha256"])


def fx_file(settings, day):
    output = temporary_file(".json")
    json.dump(generate_fx_rates(settings, day), output)
    output.close()
    return output.name, 1


def run(settings=None, writer=None, now=None):
    settings = settings or Settings.from_env()
    writer = writer or GCSWriter(settings.bucket_name, settings.project_id)
    now = now or datetime.now(timezone.utc)
    latest = settings.data_date

    for back in range(settings.backfill_days - 1, -1, -1):
        day = latest - timedelta(days=back)
        if "fx" in settings.files:
            publish(writer, f"fx_rates/data_date={day}/rates.json",
                    lambda: fx_file(settings, day), "json")
        if "items" in settings.files:
            due = due_time(settings, day)
            if now < due:
                log("items_not_due_yet", data_date=str(day), expected_at=due.isoformat())
            else:
                publish(writer, f"order_items/data_date={day}/daily.csv",
                        lambda: generate_order_items(settings, day), "csv")

    if "items" in settings.files:
        for age in settings.correction_days:
            day = latest - timedelta(days=age)
            publish(writer, f"order_items/data_date={day}/corrected-{latest}.csv",
                    lambda: generate_order_items(settings, day, age), "csv")

    if "customers" in settings.files:
        publish(writer, f"customers/data_date={latest}/customers.csv",
                lambda: generate_customers(settings), "csv")

    if "products" in settings.files and (latest.weekday() == 6 or settings.force_products):
        publish(writer, f"products/data_date={latest}/products.csv",
                lambda: generate_products(settings), "csv")

    log("generation_completed", data_date=str(latest))


if __name__ == "__main__":
    run()
