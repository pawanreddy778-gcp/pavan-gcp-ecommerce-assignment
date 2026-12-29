import os
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone


def env_bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    bucket_name: str = ""
    project_id: str = ""
    data_date: date = date(2026, 12, 1)
    backfill_days: int = 1
    files: tuple = ("items", "customers", "products", "fx")
    seed: int = 20261228
    # These four must match the orders API.
    api_seed: int = 20261228
    dataset_start: date = date(2026, 10, 25)
    dataset_days: int = 90
    orders_per_day: int = 16667
    customers_count: int = 200_000
    products_count: int = 5_000
    malformed_rate: float = 0.0005
    mismatch_rate: float = 0.001
    late_probability: float = 0.2
    max_late_hours: int = 6
    correction_days: tuple = (4,)
    force_products: bool = False
    missing_fx_rate: bool = False
    additive_schema_drift: bool = False
    breaking_schema_drift: bool = False

    @classmethod
    def from_env(cls):
        yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
        rate = float(os.getenv("MALFORMED_RATE", "0.0005"))
        if not 0 <= rate <= 1:
            raise ValueError("MALFORMED_RATE must be between 0 and 1")
        return cls(
            bucket_name=os.environ["LANDING_BUCKET"],
            project_id=os.getenv("GCP_PROJECT", ""),
            data_date=date.fromisoformat(os.getenv("DATA_DATE") or yesterday.isoformat()),
            backfill_days=int(os.getenv("BACKFILL_DAYS", "1")),
            files=tuple(os.getenv("FILES", "items+customers+products+fx").split("+")),
            seed=int(os.getenv("GENERATOR_SEED", "20261228")),
            customers_count=max(200_000, int(os.getenv("CUSTOMERS_COUNT", "200000"))),
            products_count=max(5_000, int(os.getenv("PRODUCTS_COUNT", "5000"))),
            malformed_rate=rate,
            mismatch_rate=float(os.getenv("MISMATCH_RATE", "0.001")),
            late_probability=float(os.getenv("LATE_PROBABILITY", "0.2")),
            max_late_hours=int(os.getenv("MAX_LATE_HOURS", "6")),
            correction_days=tuple(
                int(x) for x in os.getenv("CORRECTION_DAYS", "4").split("+") if x
            ),
            force_products=env_bool("FORCE_PRODUCTS"),
            missing_fx_rate=env_bool("MISSING_FX_RATE"),
            additive_schema_drift=env_bool("ADDITIVE_SCHEMA_DRIFT"),
            breaking_schema_drift=env_bool("BREAKING_SCHEMA_DRIFT"),
        )
