import csv
import random
from datetime import datetime, timezone

from faker import Faker
from storage.gcs_writer import temporary_file


FIELDS = [
    "customer_id", "name", "email", "phone", "address",
    "region", "segment", "marketing_consent", "updated_at",
]


def generate_customers(settings):
    fake = Faker("en_US")
    fake.seed_instance(settings.seed)
    rng = random.Random(settings.seed)

    output = temporary_file(".csv")
    writer = csv.DictWriter(output, fieldnames=FIELDS)
    writer.writeheader()

    regions = ["US", "UK", "IN", "EU"]
    segments = ["retail", "business", "enterprise"]

    changed_count = max(1, round(settings.customers_count * 0.005))
    changed_ids = set(rng.sample(range(settings.customers_count), changed_count))

    timestamp = datetime.combine(
        settings.data_date,
        datetime.min.time(),
        tzinfo=timezone.utc,
    ).isoformat().replace("+00:00", "Z")

    for index in range(settings.customers_count):
        customer_rng = random.Random(settings.seed + index)
        region = regions[customer_rng.randrange(len(regions))]
        consent = "Y" if customer_rng.random() < 0.65 else "N"

        # Stable base values, with a deterministic daily change to 0.5%.
        if index in changed_ids:
            region = regions[(regions.index(region) + 1) % len(regions)]
            consent = "N" if consent == "Y" else "Y"

        row = {
            "customer_id": f"CUST-{index + 1:08d}",
            "name": fake.name(),
            "email": fake.email(),
            "phone": fake.phone_number(),
            "address": fake.street_address().replace("\n", " "),
            "region": region,
            "segment": segments[customer_rng.randrange(len(segments))],
            "marketing_consent": consent,
            "updated_at": timestamp,
        }

        if settings.additive_schema_drift:
            row["loyalty_tier"] = (
                "gold" if index % 20 == 0 else
                "silver" if index % 5 == 0 else "standard"
            )

        writer.writerow(row)

    output.flush()
    output.close()
    return output.name, settings.customers_count