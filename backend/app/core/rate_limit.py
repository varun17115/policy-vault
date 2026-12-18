import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, status

from app.core.config import get_settings


class InMemoryRateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check_and_increment(self, key: str, max_attempts: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._buckets[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= max_attempts:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many attempts. Please try again later.",
                )
            q.append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._buckets.pop(key, None)


_memory_limiter = InMemoryRateLimiter()


def check_login_rate_limit(identifier: str) -> None:
    settings = get_settings()
    key = f"login_rl:{identifier}"
    try:
        import redis
        r = redis.from_url(settings.REDIS_URL, socket_connect_timeout=0.3, socket_timeout=0.3)
        count = r.incr(key)
        if count == 1:
            r.expire(key, settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS)
        if count > settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many login attempts. Please try again later.",
            )
    except HTTPException:
        raise
    except Exception:
        _memory_limiter.check_and_increment(
            key,
            settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS,
            settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
        )


def reset_login_rate_limit(identifier: str) -> None:
    settings = get_settings()
    key = f"login_rl:{identifier}"
    try:
        import redis
        r = redis.from_url(settings.REDIS_URL, socket_connect_timeout=0.3, socket_timeout=0.3)
        r.delete(key)
    except Exception:
        _memory_limiter.reset(key)
