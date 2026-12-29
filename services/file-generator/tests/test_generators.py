from datetime import date
import csv
import json
import os
import tempfile

from config import Settings
from generators.orders import generate_order_items
from generators.customers import generate_customers
from generators.products import generate_products
from generators.fx_rates import generate_fx_rates


def settings():
    return Settings(
        project_id="test-project",
        bucket_name="test-bucket",
        data_date=date(2026, 12, 28),
        output_prefix="test",
        seed=1234,
        customers_count=200000,
        products_count=5000,
        orders_per_day=100,
        max_late_hours=6,
        late_delivery=True,
        correction_enabled=True,
        malformed_rate=0.0005,
        missing_fx_rate=False,
        additive_schema_drift=False,
        breaking_schema_drift=False,
        run_id="test-run",
    )


def test_order_items_csv_has_expected_columns():
    path, rows = generate_order_items(settings(), date(2026, 12, 28))
    try:
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            assert reader.fieldnames == [
                "order_id", "item_id", "product_id",
                "quantity", "unit_price", "updated_at",
            ]
            assert rows > 0
            assert next(reader)["order_id"].startswith("ORD-")
    finally:
        os.remove(path)


def test_customer_snapshot_has_minimum_rows():
    path, rows = generate_customers(settings())
    try:
        assert rows >= 200000
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            assert "marketing_consent" in reader.fieldnames
            assert "email" in reader.fieldnames
    finally:
        os.remove(path)


def test_product_snapshot_has_minimum_rows():
    path, rows = generate_products(settings())
    try:
        assert rows >= 5000
    finally:
        os.remove(path)


def test_fx_rates_can_be_missing():
    config = settings()
    object.__setattr__(config, "missing_fx_rate", True)
    rates = generate_fx_rates(config)
    assert "INR" not in rates["rates_to_usd"]