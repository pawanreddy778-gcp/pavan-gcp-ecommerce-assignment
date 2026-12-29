import csv
import json
import os
import random
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

from config import Settings
from generators.customers import generate_customers
from generators.orders import (
    due_time, generate_order_items, order_lines, order_total_cents, orders_created_on,
)

DAY = date(2026, 12, 1)
SMALL = Settings(orders_per_day=100, customers_count=300, malformed_rate=0, mismatch_rate=0)


def read(path):
    with open(path, newline="", encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    os.remove(path)
    return lines


def test_line_totals_match_the_api_order_total():
    for index in orders_created_on(SMALL, DAY):
        lines, _ = order_lines(SMALL, index)
        assert sum(q * p for q, p in lines) == order_total_cents(SMALL, index)


def test_order_ids_use_the_api_index():
    index = next(iter(orders_created_on(SMALL, DAY)))
    path, _ = generate_order_items(SMALL, DAY)
    assert read(path)[1].startswith(f"ORD-{index + 1:010d},")


def test_malformed_rate_is_applied_per_row():
    path, rows = generate_order_items(replace(SMALL, malformed_rate=0.05), DAY)
    good = 0
    for line in read(path)[1:]:
        fields = line.split(",")
        good += len(fields) == 6 and '"' not in line and fields[3].isdigit()
    assert rows - good == round(rows * 0.05)


def test_schema_drift_changes_headers_without_crashing():
    path, _ = generate_order_items(replace(SMALL, breaking_schema_drift=True), DAY)
    assert "price" in read(path)[0].split(",")
    path, _ = generate_customers(replace(SMALL, additive_schema_drift=True))
    assert read(path)[0].endswith(",loyalty_tier")


def test_late_file_is_due_after_the_normal_time():
    late = replace(SMALL, late_probability=1.0)
    normal = datetime(2026, 12, 2, 2, tzinfo=timezone.utc)
    assert normal < due_time(late, DAY) <= normal + timedelta(hours=6)
