import os
from dataclasses import dataclass
from datetime import date


def env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {
        "1", "true", "yes", "on"
    }


@dataclass(frozen=True)
class Settings:
    project_id: str
    bucket_name: str
    data_date: date
    output_prefix: str
    seed: int
    customers_count: int
    products_count: int
    orders_per_day: int
    max_late_hours: int
    late_delivery: bool
    correction_enabled: bool
    malformed_rate: float
    missing_fx_rate: bool
    additive_schema_drift: bool
    breaking_schema_drift: bool
    run_id: str

    @classmethod
    def from_env(cls):
        bucket = os.environ["LANDING_BUCKET"]
        data_date = date.fromisoformat(
            os.getenv("DATA_DATE", date.today().isoformat())
        )

        malformed_rate = float(os.getenv("MALFORMED_RATE", "0.0005"))
        if not 0 <= malformed_rate <= 1:
            raise ValueError("MALFORMED_RATE must be between 0 and 1")

        return cls(
            project_id=os.getenv("GCP_PROJECT", ""),
            bucket_name=bucket,
            data_date=data_date,
            output_prefix=os.getenv("OUTPUT_PREFIX", "file-generator"),
            seed=int(os.getenv("GENERATOR_SEED", "20261228")),
            customers_count=max(200_000, int(os.getenv("CUSTOMERS_COUNT", "200000"))),
            products_count=max(5_000, int(os.getenv("PRODUCTS_COUNT", "5000"))),
            orders_per_day=int(os.getenv("ORDERS_PER_DAY", "16667")),
            max_late_hours=int(os.getenv("MAX_LATE_HOURS", "6")),
            late_delivery=env_bool("LATE_DELIVERY", True),
            correction_enabled=env_bool("CORRECTION_ENABLED", True),
            malformed_rate=malformed_rate,
            missing_fx_rate=env_bool("MISSING_FX_RATE", False),
            additive_schema_drift=env_bool("ADDITIVE_SCHEMA_DRIFT", False),
            breaking_schema_drift=env_bool("BREAKING_SCHEMA_DRIFT", False),
            run_id=os.getenv("RUN_ID", "manual"),
        )
