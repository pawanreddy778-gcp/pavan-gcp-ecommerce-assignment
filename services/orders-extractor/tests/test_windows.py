from datetime import date, timezone

from extractor.windows import (
    format_api_timestamp,
    get_extraction_window,
)


def test_logical_date_window():
    start, end = get_extraction_window(
        date(2026, 12, 28)
    )

    assert start.isoformat() == (
        "2026-12-28T00:00:00+00:00"
    )

    assert end.isoformat() == (
        "2026-12-29T00:00:00+00:00"
    )

    assert start.tzinfo == timezone.utc
    assert end.tzinfo == timezone.utc


def test_api_timestamp_format():
    start, _ = get_extraction_window(
        date(2026, 12, 28)
    )

    assert format_api_timestamp(start) == (
        "2026-12-28T00:00:00Z"
    )