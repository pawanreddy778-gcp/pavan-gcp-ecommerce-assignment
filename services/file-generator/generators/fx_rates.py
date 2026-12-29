from datetime import datetime, timezone


def generate_fx_rates(settings):
    rates = {
        "date": settings.data_date.isoformat(),
        "base_currency": "USD",
        "rates_to_usd": {
            "USD": 1.0,
            "EUR": 1.08,
            "GBP": 1.27,
            "INR": 0.012,
        },
        "updated_at": datetime.combine(
            settings.data_date,
            datetime.min.time(),
            tzinfo=timezone.utc,
        ).isoformat().replace("+00:00", "Z"),
    }

    if settings.missing_fx_rate:
        # Simulate an unavailable currency rate without silently substituting it.
        rates["rates_to_usd"].pop("INR")

    return rates