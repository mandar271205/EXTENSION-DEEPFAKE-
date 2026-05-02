import time
from collections import defaultdict, deque

from fastapi import HTTPException

from config import settings


_requests: dict[str, deque[float]] = defaultdict(deque)


def check_rate_limit(client_id: str) -> None:
    now = time.time()
    window_start = now - 60
    bucket = _requests[client_id]
    while bucket and bucket[0] < window_start:
        bucket.popleft()
    if len(bucket) >= settings.RATE_LIMIT_PER_MINUTE:
        raise HTTPException(status_code=429, detail="Rate limit exceeded")
    bucket.append(now)
