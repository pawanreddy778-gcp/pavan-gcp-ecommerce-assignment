import threading
import time


class RateLimiter:
    """
    Thread-safe process-level rate limiter.

    The extractor Cloud Run Job should run with one task and
    one worker. Airflow should prevent overlapping runs.
    """

    def __init__(self, requests_per_second=5):
        if requests_per_second <= 0:
            raise ValueError(
                "requests_per_second must be positive"
            )

        self.interval = 1.0 / requests_per_second
        self.lock = threading.Lock()
        self.last_request_time = 0.0

    def wait(self):
        with self.lock:
            now = time.monotonic()

            elapsed = now - self.last_request_time
            wait_seconds = self.interval - elapsed

            if wait_seconds > 0:
                time.sleep(wait_seconds)

            self.last_request_time = time.monotonic()