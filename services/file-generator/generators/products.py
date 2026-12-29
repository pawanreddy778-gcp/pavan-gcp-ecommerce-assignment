import csv

from storage.gcs_writer import temporary_file

FIELDS = ["product_id", "product_name", "category", "list_price", "updated_at"]
CATEGORIES = ["Home", "Electronics", "Furniture", "Kitchen",
              "Garden", "Clothing", "Sports", "Office"]


def generate_products(settings):
    week = settings.data_date.isocalendar().week
    stamp = f"{settings.data_date.isoformat()}T00:00:00Z"
    output = temporary_file(".csv")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(FIELDS)
    for number in range(1, settings.products_count + 1):
        price = 10 + (number * 37) % 2000
        category = number % 8
        if (number + week) % 100 == 0:  # about 1% change each week
            price = price * 1.07
            category = (category + 1) % 8
        writer.writerow([f"P{number:05d}", f"Product {number:05d}",
                         CATEGORIES[category], f"{price:.2f}", stamp])
    output.close()
    return output.name, settings.products_count
