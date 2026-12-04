import time
from django.core.cache import cache
from core.responses import ApiError
def hit(key, limit, window_s):
    """Fixed-window counter. Raises 429 when exceeded."""
    k = f"rl:{key}:{int(time.time() // window_s)}"
    n = cache.get(k, 0) + 1
    cache.set(k, n, window_s)
    if n > limit: raise ApiError(429, "RATE_LIMITED", "محاولات كثيرة، حاول بعد قليل")
