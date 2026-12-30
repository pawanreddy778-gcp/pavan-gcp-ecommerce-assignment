from datetime import datetime
from decimal import Decimal

import pytest

import transforms as T


def test_latest_keeps_newest_version(spark):
    df = spark.createDataFrame(
        [("A", "old", datetime(2026, 12, 1)), ("A", "new", datetime(2026, 12, 2))],
        "order_id string, value string, updated_ts timestamp")
    assert [r.value for r in T.latest(df, ["order_id"]).collect()] == ["new"]


def test_bad_items_get_a_reason_code(spark):
    ts = "2026-12-01T02:00:00Z"
    df = spark.createDataFrame(
        [("O", "1", "P", "2", "5.00", ts, None),
         ("O", "2", "P", "x", "5.00", ts, None)],
        "order_id string, item_id string, product_id string, quantity string, "
        "unit_price string, updated_at string, _corrupt string")
    good, bad = T.validate_items(df)
    assert good.count() == 1
    assert bad.first().reason_code == "BAD_QUANTITY"


def test_reconciliation_classifies_every_order(spark):
    orders = spark.createDataFrame(
        [("A", Decimal("10.00"), "d"), ("B", Decimal("10.00"), "d"),
         ("C", Decimal("10.00"), "d")],
        "order_id string, order_total decimal(12,2), order_date string")
    items = spark.createDataFrame(
        [("A", Decimal("10.00"), "d"), ("B", Decimal("9.00"), "d"),
         ("Z", Decimal("1.00"), "d")],
        "order_id string, line_total decimal(14,2), order_date string")
    result = {r.order_id: r.reconciliation_status
              for r in T.reconcile(orders, items).collect()}
    assert result == {"A": "matched", "B": "mismatch",
                      "C": "items_pending", "Z": "order_pending"}


def test_threshold():
    assert T.check_threshold("items", 1, 2000, 0.01) == 0.0005
    with pytest.raises(ValueError):
        T.check_threshold("items", 5, 100, 0.01)