import csv
import random
from datetime import date, datetime, time, timedelta, timezone

from storage.gcs_writer import temporary_file


FIELDS = [
    "order_id", "item_id", "product_id",
    "quantity", "unit_price", "updated_at",
]


def generate_order_items(settings, target_date: date, correction: int = 0):
    rng = random.Random(
        settings.seed + int(target_date.strftime("%Y%m%d")) + correction
    )
    output = temporary_file(".csv")
    writer = csv.DictWriter(output, fieldnames=FIELDS)
    writer.writeheader()

    rows = 0
    malformed_count = int(settings.orders_per_day * settings.malformed_rate)

    for index in range(settings.orders_per_day):
        order_number = (
            (target_date - date(2026, 10, 25)).days * settings.orders_per_day
            + index + 1
        )
        order_id = f"ORD-{order_number:010d}"
        item_count = rng.randint(1, 4)

        for item_index in range(item_count):
            quantity = rng.randint(1, 5)
            unit_price = round(rng.uniform(5, 1500), 2)

            if correction:
                # Deterministic corrected quantity/price for historical files.
                if (index + item_index) % 10 == 0:
                    quantity = min(quantity + correction % 3 + 1, 10)
                if (index + item_index) % 13 == 0:
                    unit_price = round(unit_price * 1.05, 2)

            updated_at = datetime.combine(
                target_date, time(2, 0), tzinfo=timezone.utc
            ) + timedelta(seconds=index * 3 + item_index)

            row = {
                "order_id": order_id,
                "item_id": f"{order_id}-ITEM-{item_index + 1}",
                "product_id": f"P{rng.randint(1, 5000):05d}",
                "quantity": quantity,
                "unit_price": f"{unit_price:.2f}",
                "updated_at": updated_at.isoformat().replace("+00:00", "Z"),
            }

            # The breaking change is intentionally incompatible.
            if settings.breaking_schema_drift:
                row["price"] = row.pop("unit_price")

            writer.writerow(row)
            rows += 1

    output.flush()

    # Add malformed records after valid CSV rows. They are deliberate test data.
    if malformed_count:
        output.write("ORD-BAD,ITEM-BAD,P00001,not-a-number,broken,not-a-timestamp\n")
        rows += 1

    output.close()
    return output.name, rows


def delivery_date(settings, target_date: date) -> date:
    """A deterministic delay of up to the configured six hours."""
    rng = random.Random(
        settings.seed + int(target_date.strftime("%Y%m%d")) + 991
    )
    delay_hours = rng.randint(0, settings.max_late_hours)
    return target_date + timedelta(days=1 if delay_hours > 0 else 0)


def scheduled_order_dates(settings):
    """Return today's feed and corrected historical feeds D-1 through D-7."""
    dates = [(settings.data_date, 0)]

    if settings.correction_enabled:
        for days_ago in range(1, 8):
            dates.append((settings.data_date - timedelta(days=days_ago), days_ago))

    return dates
