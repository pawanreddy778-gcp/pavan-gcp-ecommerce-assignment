import csv
import random
from datetime import datetime, timezone

from storage.gcs_writer import temporary_file


FIELDS = ["product_id", "product_name", "category", "list_price", "updated_at"]


def generate_products(settings):
    rng = random.Random(settings.seed + 700)
    output = temporary_file(".csv")
    writer = csv.DictWriter(output, fieldnames=FIELDS)
    writer.writeheader()

    categories = [
        "Home", "Electronics", "Furniture", "Kitchen",
        "Garden", "Clothing", "Sports", "Office",
    ]

    timestamp = datetime.combine(
        settings.data_date,
        datetime.min.time(),
        tzinfo=timezone.utc,
    ).isoformat().replace("+00:00", "Z")

    for index in range(settings.products_count):
        # Weekly catalog changes are deterministic for a given run date.
        base_price = round(10 + ((index * 37) % 2000), 2)
        if index % 10 == 0:
            base_price = round(base_price * (1 + rng.uniform(-0.08, 0.12)), 2)

        writer.writerow({
            "product_id": f"P{index + 1:05d}",
            "product_name": f"Product {index + 1:05d}",
            "category": categories[(index + settings.data_date.isocalendar().week) % len(categories)],
            "list_price": f"{base_price:.2f}",
            "updated_at": timestamp,
        })

    output.flush()
    output.close()
    return output.name, settings.products_count