"""Thread-safe sliding-window authentication rate limiter."""

import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict

from app.core.config import get_settings
from app.core.exceptions import RateLimitError


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._attempts: Dict[str, Deque[float]] = defaultdict(deque)

    def check_and_record(self, key: str) -> None:
        settings = get_settings()
        self.check_and_record_custom(
            key,
            max_attempts=settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS,
            window_seconds=settings.AUTH_RATE_LIMIT_WINDOW_SECONDS,
        )

    def check_and_record_custom(
        self, key: str, *, max_attempts: int, window_seconds: int = 60
    ) -> None:
        now = time.monotonic()

        with self._lock:
            q = self._attempts[key]
            while q and (now - q[0]) > window_seconds:
                q.popleft()
            if len(q) >= max_attempts:
                raise RateLimitError(
                    f"Rate limit exceeded ({max_attempts} attempts per {window_seconds}s). Please wait."
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._attempts.clear()


auth_rate_limiter = SlidingWindowRateLimiter()
inference_rate_limiter = SlidingWindowRateLimiter()
