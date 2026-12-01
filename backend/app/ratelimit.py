"""Fixed-window rate limit. INCR and EXPIRE run atomically in one Lua script."""

SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return {count, redis.call('TTL', KEYS[1])}
"""


def hit(client, key: str, limit: int, window_seconds: int = 60) -> tuple[bool, int]:
    """Return (allowed, retry_after_seconds)."""
    count, ttl = client.eval(SCRIPT, 1, f"rl:{key}", window_seconds)
    return int(count) <= limit, max(int(ttl), 1)
