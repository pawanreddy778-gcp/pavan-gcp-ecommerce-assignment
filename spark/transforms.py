"""Pure DataFrame transformations, kept free of I/O so they can be unit tested."""
import hashlib
import hmac

from pyspark.sql import Window
from pyspark.sql import functions as F
from pyspark.sql.types import StringType

STATUSES = ["placed", "completed", "cancelled", "refunded"]
CURRENCIES = ["USD", "EUR", "GBP", "INR"]


def is_true(condition):
    return F.coalesce(condition, F.lit(False))


def split_by_rules(df, rules):
    """Return (good, bad). Each bad row gets the first rule that it breaks."""
    reason = F.coalesce(*[F.when(~is_true(ok), F.lit(code)) for code, ok in rules])
    checked = df.withColumn("reason_code", reason)
    good = checked.filter(F.col("reason_code").isNull()).drop("reason_code")
    return good, checked.filter(F.col("reason_code").isNotNull())


def validate_orders(df):
    typed = (df
             .withColumn("created_ts", F.to_timestamp("created_at"))
             .withColumn("updated_ts", F.to_timestamp("updated_at"))
             .withColumn("order_total", F.col("order_total").cast("decimal(12,2)")))
    return split_by_rules(typed, [
        ("MISSING_ID", F.col("order_id").isNotNull() & F.col("customer_id").isNotNull()),
        ("BAD_STATUS", F.col("order_status").isin(STATUSES)),
        ("BAD_CURRENCY", F.col("currency").isin(CURRENCIES)),
        ("BAD_TOTAL", F.col("order_total") >= 0),
        ("BAD_TIMESTAMP", F.col("created_ts") <= F.col("updated_ts")),
    ])


def validate_items(df):
    typed = (df
             .withColumn("quantity_n", F.col("quantity").cast("int"))
             .withColumn("unit_price_n", F.col("unit_price").cast("decimal(12,2)"))
             .withColumn("updated_ts", F.to_timestamp("updated_at")))
    return split_by_rules(typed, [
        ("MALFORMED_ROW", F.col("_corrupt").isNull()),
        ("MISSING_ID", F.col("order_id").isNotNull() & F.col("item_id").isNotNull()
         & F.col("product_id").isNotNull()),
        ("BAD_QUANTITY", F.col("quantity_n") > 0),
        ("BAD_PRICE", F.col("unit_price_n") >= 0),
        ("BAD_TIMESTAMP", F.col("updated_ts").isNotNull()),
    ])


def latest(df, keys):
    """Keep the newest version of each key, with a deterministic tie-breaker."""
    row_hash = F.sha2(F.to_json(F.struct(*sorted(df.columns))), 256)
    window = Window.partitionBy(*keys).orderBy(F.col("updated_ts").desc(), row_hash.desc())
    return (df.withColumn("_rank", F.row_number().over(window))
            .filter("_rank = 1").drop("_rank"))


def tokenizer(key: bytes):
    """Keyed, stable customer token (HMAC-SHA256)."""
    def token(value):
        if value is None:
            return None
        return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()
    return F.udf(token, StringType())


def point_in_time_customers(orders, customers):
    """Use the latest snapshot on or before the order date, else the first one after."""
    snapshots = customers.select(
        "customer_key", "snapshot_date",
        F.col("region").alias("region_at_order"),
        F.col("segment").alias("segment_at_order"))
    before = is_true(F.col("snapshot_date") <= F.col("order_date"))
    window = Window.partitionBy("order_id").orderBy(
        before.desc(),
        F.abs(F.datediff("order_date", "snapshot_date")).asc())
    return (orders.join(snapshots, "customer_key", "left")
            .withColumn("_rank", F.row_number().over(window))
            .filter("_rank = 1")
            .withColumn("customer_inferred", F.col("snapshot_date").isNull())
            .drop("_rank", "snapshot_date"))


def add_usd(orders, rates):
    """A missing rate leaves the USD amount empty and flagged, never guessed."""
    joined = orders.join(
        F.broadcast(rates),
        (orders.order_date == rates.rate_date) & (orders.currency == rates.rate_currency),
        "left")
    return (joined
            .withColumn("order_total_usd",
                        (F.col("order_total") * F.col("rate_to_usd")).cast("decimal(14,2)"))
            .withColumn("fx_status",
                        F.when(F.col("rate_to_usd").isNull(), "missing").otherwise("ok"))
            .drop("rate_date", "rate_currency"))


def reconcile(orders, items, tolerance=0.01):
    totals = items.groupBy("order_id").agg(
        F.sum("line_total").alias("item_total"),
        F.min("order_date").alias("item_date"))
    heads = orders.select("order_id", "order_total", "order_date")
    status = (F.when(F.col("order_total").isNull(), "order_pending")
              .when(F.col("item_total").isNull(), "items_pending")
              .when(F.abs(F.col("order_total") - F.col("item_total")) <= tolerance, "matched")
              .otherwise("mismatch"))
    return (heads.join(totals, "order_id", "full_outer")
            .withColumn("reconciliation_status", status)
            .withColumn("order_date", F.coalesce("order_date", "item_date"))
            .drop("item_date"))


def check_threshold(name, bad, total, limit):
    ratio = bad / total if total else 0.0
    if ratio > limit:
        raise ValueError(
            f"{name}: {bad} of {total} rows are bad ({ratio:.2%}), limit is {limit:.2%}")
    return ratio