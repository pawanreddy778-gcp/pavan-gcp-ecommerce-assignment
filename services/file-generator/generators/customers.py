import csv
from datetime import datetime, time, timedelta

from faker import Faker

from storage.gcs_writer import temporary_file

FIELDS = [
    "customer_id", "name", "email", "phone", "address",
    "region", "segment", "marketing_consent", "updated_at",
]
REGIONS = ["US", "UK", "IN", "EU"]
SEGMENTS = ["retail", "business", "enterprise"]


def snapshot_ids(settings):
    """Some customers join the snapshot days after their first orders."""
    day = (settings.data_date - settings.dataset_start).days
    number = 0
    produced = 0
    while produced < settings.customers_count:
        number += 1
        if number % 1000 == 7 and day < (number // 1000) % 90:
            continue
        produced += 1
        yield number


def attributes(settings, number):
    """Each day a different 0.5% of customers changes region or consent."""
    day = (settings.data_date - settings.dataset_start).days
    first = number % 200
    changes = (day - first) // 200 + 1 if day >= first else 0
    region = number % 4
    consent = (number * 7) % 20 < 13
    if changes:
        if number % 2:
            region = (region + changes) % 4
        elif changes % 2:
            consent = not consent
    changed_on = settings.dataset_start + timedelta(
        days=first + 200 * (changes - 1) if changes else 0
    )
    stamp = datetime.combine(changed_on, time.min).strftime("%Y-%m-%dT%H:%M:%SZ")
    return REGIONS[region], SEGMENTS[number % 3], "Y" if consent else "N", stamp


def generate_customers(settings):
    fake = Faker("en_US")
    fields = list(FIELDS)
    if settings.additive_schema_drift:
        fields.append("loyalty_tier")

    output = temporary_file(".csv")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(fields)
    for number in snapshot_ids(settings):
        fake.seed_instance(settings.seed + number)
        region, segment, consent, stamp = attributes(settings, number)
        row = [
            f"CUST-{number:08d}", fake.name(), fake.email(), fake.phone_number(),
            fake.street_address().replace("\n", " "), region, segment, consent, stamp,
        ]
        if settings.additive_schema_drift:
            row.append("gold" if number % 20 == 0 else "standard")
        writer.writerow(row)
    output.close()
    return output.name, settings.customers_count
