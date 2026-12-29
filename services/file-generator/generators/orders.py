"""Order item files. Order IDs and totals follow the same rules as the orders API."""
import csv
import random
from datetime import date, datetime, time, timedelta, timezone

from storage.gcs_writer import temporary_file

FIELDS = ["order_id", "item_id", "product_id", "quantity", "unit_price", "updated_at"]


def orders_created_on(settings, day):
    """Yield the index of every API order created on this day (age is 0 to 30 days)."""
    midnight = datetime.combine(day, time.min)
    first = (day - settings.dataset_start).days
    for offset in range(max(0, first), min(settings.dataset_days, first + 32)):
        base = offset * settings.orders_per_day
        updated_day = midnight + timedelta(days=offset - first)
        for index in range(base, base + settings.orders_per_day):
            created = updated_day + timedelta(
                seconds=(index * 7919) % 86400 - (index * 37) % 86400,
                days=-((index * 17) % 31),
            )
            if created.date() == day:
                yield index


def order_total_cents(settings, index):
    rng = random.Random(index + settings.api_seed)
    return round(round(15 + rng.random() * 1985, 2) * 100)


def order_lines(settings, index):
    """Split the order total into 1 to 4 lines that add up exactly."""
    rng = random.Random(settings.seed + index)
    total = order_total_cents(settings, index)
    remaining = total
    lines = []
    for _ in range(rng.randint(1, 4) - 1):
        quantity = rng.randint(1, 3)
        price = (remaining // 2) // quantity
        if price < 1:
            break
        lines.append([quantity, price])
        remaining -= quantity * price
    lines.append([1, remaining])
    if rng.random() < settings.mismatch_rate:
        lines[-1][1] += 100
    return lines, rng


def product_id(settings, rng):
    # A small share of sales is for products that are not in the catalog yet.
    if rng.random() < 0.002:
        return f"P{settings.products_count + rng.randint(1, 50):05d}"
    return f"P{rng.randint(1, settings.products_count):05d}"


def generate_order_items(settings, target_date: date, correction: int = 0):
    header = list(FIELDS)
    if settings.breaking_schema_drift:
        header[header.index("unit_price")] = "price"

    rows = []
    for index in orders_created_on(settings, target_date):
        order_id = f"ORD-{index + 1:010d}"
        lines, rng = order_lines(settings, index)
        updated = datetime.combine(target_date, time(2), tzinfo=timezone.utc)
        if correction:
            updated += timedelta(days=correction)
            if index % 50 == 0:
                lines[0][0] += 1
            if index % 77 == 0:
                lines[0][1] += 250
        stamp = updated.strftime("%Y-%m-%dT%H:%M:%SZ")
        for number, (quantity, cents) in enumerate(lines, 1):
            rows.append([
                order_id, f"{order_id}-ITEM-{number}", product_id(settings, rng),
                str(quantity), f"{cents / 100:.2f}", stamp,
            ])

    bad = {}
    if settings.malformed_rate and rows:
        count = max(1, round(len(rows) * settings.malformed_rate))
        chooser = random.Random(settings.seed + target_date.toordinal())
        for n, position in enumerate(chooser.sample(range(len(rows)), count)):
            bad[position] = n % 3

    output = temporary_file(".csv")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(header)
    for position, row in enumerate(rows):
        kind = bad.get(position)
        if kind is None:
            writer.writerow(row)
        elif kind == 0:  # bad number
            writer.writerow(row[:3] + ["not-a-number"] + row[4:])
        elif kind == 1:  # broken quoting
            output.write(f'{row[0]},{row[1]},"{",".join(row[2:])}\n')
        else:  # missing columns
            writer.writerow(row[:3])
    output.close()
    return output.name, len(rows)


def delay_hours(settings, target_date: date) -> int:
    """Deterministic lateness of the daily items file."""
    rng = random.Random(settings.seed + target_date.toordinal() + 991)
    if settings.max_late_hours < 1 or rng.random() >= settings.late_probability:
        return 0
    return rng.randint(1, settings.max_late_hours)


def due_time(settings, target_date: date) -> datetime:
    """Items for day D are due at 02:00 UTC on D+1."""
    due = datetime.combine(target_date + timedelta(days=1), time(2), tzinfo=timezone.utc)
    return due + timedelta(hours=delay_hours(settings, target_date))
