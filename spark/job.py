"""Raw and landing files to processed Parquet. Publishes nothing if a check fails."""
import argparse
import base64
import json
import re
import urllib.request
from datetime import date, timedelta

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import (ArrayType, DoubleType, MapType, StringType,
                               StructField, StructType)

import transforms as T

ORDER = StructType([
    StructField(name, DoubleType() if name == "order_total" else StringType())
    for name in ["order_id", "customer_id", "order_status", "order_total",
                 "currency", "created_at", "updated_at"]])
PAGE = StructType([StructField("data", ArrayType(ORDER))])
FX = StructType([StructField("date", StringType()),
                 StructField("rates_to_usd", MapType(StringType(), DoubleType()))])
REQUIRED = {
    "order_items": ["order_id", "item_id", "product_id", "quantity",
                    "unit_price", "updated_at"],
    "customers": ["customer_id", "region", "segment", "marketing_consent", "updated_at"],
    "products": ["product_id", "category", "list_price", "updated_at"],
}


def read_secret(project, name):
    def get(url, headers):
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers)) as reply:
            return json.load(reply)
    token = get("http://metadata.google.internal/computeMetadata/v1/instance/"
                "service-accounts/default/token",
                {"Metadata-Flavor": "Google"})["access_token"]
    reply = get(f"https://secretmanager.googleapis.com/v1/projects/{project}/secrets/"
                f"{name}/versions/latest:access", {"Authorization": f"Bearer {token}"})
    value = base64.b64decode(reply["payload"]["data"]).decode("utf-8-sig").strip()
    if len(value) < 32:
        raise ValueError("Tokenization key must have at least 32 characters")
    return value.encode()


def glob(spark, pattern):
    path = spark._jvm.org.apache.hadoop.fs.Path(pattern)
    found = path.getFileSystem(spark._jsc.hadoopConfiguration()).globStatus(path)
    return sorted(str(item.getPath()) for item in (found or []))


def published(spark, pattern):
    """Data files that have their _SUCCESS marker."""
    return [p[:-len("._SUCCESS")] for p in glob(spark, pattern + "._SUCCESS")]


def read_csv(spark, source, paths):
    """Check each header against the contract, then read with an explicit schema."""
    frames = []
    for path in paths:
        header = spark.read.text(path).first()[0].strip().split(",")
        missing = [c for c in REQUIRED[source] if c not in header]
        if missing:
            raise ValueError(f"SCHEMA_BREAK source={source} missing={missing} file={path}")
        schema = StructType([StructField(c, StringType()) for c in header + ["_corrupt"]])
        data_date = re.search(r"data_date=(\d{4}-\d{2}-\d{2})", path).group(1)
        frames.append(spark.read.schema(schema)
                      .options(header=True, mode="PERMISSIVE", escape='"',
                               columnNameOfCorruptRecord="_corrupt")
                      .csv(path)
                      .withColumn("file_date", F.to_date(F.lit(data_date))))
    if not frames:
        raise ValueError(f"No published files found for {source}")
    result = frames[0]
    for frame in frames[1:]:
        result = result.unionByName(frame, allowMissingColumns=True)
    return result.cache()


def main():
    parser = argparse.ArgumentParser()
    for name in ["project", "raw", "landing", "processed", "start", "end", "run-id"]:
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--max-bad-ratio", type=float, default=0.01)
    args = parser.parse_args()
    start, end = date.fromisoformat(args.start), date.fromisoformat(args.end)
    days = [start + timedelta(n) for n in range((end - start).days + 1)]

    spark = (SparkSession.builder.appName("ecommerce-processing")
             .config("spark.sql.session.timeZone", "UTC")
             .config("spark.sql.ansi.enabled", "false")
             .config("spark.sql.adaptive.skewJoin.enabled", "true")
             .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
             .getOrCreate())
    raw, landing, out = (f"gs://{b}" for b in (args.raw, args.landing, args.processed))
    token = T.tokenizer(read_secret(args.project, "pii-tokenization-key"))

    # Orders: only extraction runs that completed.
    runs = [p[:-len("_SUCCESS")] for p in
            glob(spark, f"{raw}/orders-api/updated-date=*/window=*/_SUCCESS")]
    if not runs:
        raise ValueError("No completed extraction runs found")
    orders_raw = (spark.read.schema(PAGE).json([r + "pages/*.json" for r in runs])
                  .select(F.explode("data").alias("o")).select("o.*"))
    good, bad_orders = T.validate_orders(orders_raw)
    orders = (T.latest(good, ["order_id"])
              .withColumn("order_date", F.to_date("created_ts"))
              .filter(F.col("order_date").between(start, end))
              .withColumn("customer_key", token("customer_id"))
              .drop("customer_id", "created_at", "updated_at"))

    item_paths = [p for d in days
                  for p in published(spark, f"{landing}/order_items/data_date={d}/*.csv")]
    items_raw = read_csv(spark, "order_items", item_paths)
    good, bad_items = T.validate_items(items_raw)
    items = (T.latest(good, ["item_id"])
             .select("order_id", "item_id", "product_id",
                     F.col("quantity_n").alias("quantity"),
                     F.col("unit_price_n").alias("unit_price"),
                     (F.col("quantity_n") * F.col("unit_price_n"))
                     .cast("decimal(14,2)").alias("line_total"),
                     "updated_ts", F.col("file_date").alias("order_date")))

    customers_raw = read_csv(spark, "customers", published(
        spark, f"{landing}/customers/data_date=*/customers.csv"))
    good, bad_customers = T.split_by_rules(
        customers_raw.withColumn("updated_ts", F.to_timestamp("updated_at")), [
            ("MALFORMED_ROW", F.col("_corrupt").isNull()),
            ("MISSING_ID", F.col("customer_id").isNotNull()),
            ("BAD_CONSENT", F.col("marketing_consent").isin("Y", "N")),
        ])
    keep = ["region", "segment", "marketing_consent", "updated_ts"]
    keep += [c for c in ["loyalty_tier"] if c in good.columns]
    customers = (T.latest(good, ["customer_id", "file_date"])
                 .select(token("customer_id").alias("customer_key"), *keep,
                         F.col("file_date").alias("snapshot_date")))

    products_raw = read_csv(spark, "products", published(
        spark, f"{landing}/products/data_date=*/products.csv"))
    products = (T.latest(products_raw.filter("_corrupt is null")
                         .withColumn("updated_ts", F.to_timestamp("updated_at")),
                         ["product_id"])
                .select("product_id", "product_name", "category",
                        F.col("list_price").cast("decimal(12,2)").alias("list_price"),
                        "updated_ts", F.col("file_date").alias("snapshot_date")))

    fx_paths = [p for d in days
                for p in published(spark, f"{landing}/fx_rates/data_date={d}/rates.json")]
    if fx_paths:
        rates = (spark.read.schema(FX).json(fx_paths)
                 .select(F.to_date("date").alias("rate_date"),
                         F.explode("rates_to_usd").alias("rate_currency", "rate_to_usd")))
    else:
        rates = spark.createDataFrame(
            [], "rate_date date, rate_currency string, rate_to_usd double")

    # Quarantine first, then apply the thresholds, then publish.
    customer_bad = bad_customers.select(
        token("customer_id").alias("record"), "reason_code")
    quarantine = (
        bad_orders.select(F.lit("orders").alias("dataset"),
                          F.col("order_id").alias("record"), "reason_code")
        .unionByName(bad_items.select(
            F.lit("order_items").alias("dataset"),
            F.to_json(F.struct(*REQUIRED["order_items"], "_corrupt")).alias("record"),
            "reason_code"))
        .unionByName(customer_bad.select(
            F.lit("customers").alias("dataset"), "record", "reason_code")))
    quarantine.write.mode("overwrite").parquet(f"{out}/quarantine/run_id={args.run_id}")

    summary = {"run_id": args.run_id, "start": args.start, "end": args.end}
    for name, bad, source in [("orders", bad_orders, orders_raw),
                              ("order_items", bad_items, items_raw),
                              ("customers", bad_customers, customers_raw)]:
        bad_count, total = bad.count(), source.count()
        T.check_threshold(name, bad_count, total, args.max_bad_ratio)
        summary[f"{name}_read"], summary[f"{name}_bad"] = total, bad_count

    enriched = T.add_usd(T.point_in_time_customers(orders, customers), rates).cache()
    reconciliation = T.reconcile(orders, items).cache()
    catalog = F.broadcast(products.select("product_id", "category"))
    item_facts = (items.join(catalog, "product_id", "left")
                  .withColumn("product_inferred", F.col("category").isNull()))

    for name, frame, partition in [
            ("orders", enriched, "order_date"),
            ("order_items", item_facts, "order_date"),
            ("reconciliation", reconciliation, "order_date"),
            ("customers", customers, "snapshot_date"),
            ("products", products, "snapshot_date"),
            ("fx_rates", rates, "rate_date")]:
        (frame.withColumn("run_id", F.lit(args.run_id))
         .repartition(partition)
         .write.mode("overwrite").partitionBy(partition).parquet(f"{out}/{name}"))

    summary["orders_published"] = enriched.count()
    summary["fx_missing"] = enriched.filter("fx_status = 'missing'").count()
    summary["reconciliation"] = {
        row["reconciliation_status"]: row["count"]
        for row in reconciliation.groupBy("reconciliation_status").count().collect()}
    (spark.createDataFrame([(json.dumps(summary),)], "value string")
     .coalesce(1).write.mode("overwrite").text(f"{out}/_runs/run_id={args.run_id}"))
    print(json.dumps({"event": "processing_completed", **summary}))


if __name__ == "__main__":
    main()