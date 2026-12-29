def generate_fx_rates(settings, target_date=None):
    day = target_date or settings.data_date
    rates = {"USD": 1.0, "EUR": 1.08, "GBP": 1.27, "INR": 0.012}
    if settings.missing_fx_rate:
        rates.pop("INR")
    return {
        "date": day.isoformat(),
        "base_currency": "USD",
        "rates_to_usd": rates,
        "updated_at": f"{day.isoformat()}T00:00:00Z",
    }
