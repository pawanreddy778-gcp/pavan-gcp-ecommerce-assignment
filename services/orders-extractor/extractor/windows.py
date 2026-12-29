
from datetime import date, datetime, time, timedelta, timezone


def get_extraction_window(logical_date):
    if isinstance(logical_date, str):
        logical_date = date.fromisoformat(logical_date)

    if isinstance(logical_date, datetime):
        logical_date = logical_date.date()

    if not isinstance(logical_date, date):
        raise TypeError(
            "logical_date must be a date, datetime, or YYYY-MM-DD string"
        )

    start = datetime.combine(
        logical_date,
        time.min,
        tzinfo=timezone.utc,
    )

    end = start + timedelta(days=1)

    return start, end


def format_api_timestamp(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)

    return (
        value.astimezone(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )
