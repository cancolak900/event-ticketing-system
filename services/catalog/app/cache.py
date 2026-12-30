"""Event details in Redis (cache-aside).

Redis is an optimization, never a dependency: every failure falls back to DynamoDB. After an error the
cache is skipped for a few seconds, so a dead Redis does not add its timeout to each request.
"""
import json
import logging
import random
import time
from functools import lru_cache

import redis

from app.config import get_settings

log = logging.getLogger("catalog")
PAUSE_AFTER_ERROR = 5

# Entries are "<version>|<json>". A slow reader holding an old copy cannot replace a newer one.
SET_IF_NEWER = """
local current = redis.call('GET', KEYS[1])
if current and tonumber(string.match(current, '^(%d+)|')) >= tonumber(ARGV[1]) then return 0 end
redis.call('SET', KEYS[1], ARGV[1] .. '|' .. ARGV[2], 'EX', ARGV[3])
return 1
"""


class EventCache:
    def __init__(self, client: redis.Redis, ttl: int, enabled: bool = True):
        self._redis, self._ttl, self._enabled = client, ttl, enabled
        self._skip_until = 0.0

    @property
    def active(self) -> bool:
        return self._enabled and time.monotonic() >= self._skip_until

    def _failed(self, e: redis.RedisError) -> None:
        self._skip_until = time.monotonic() + PAUSE_AFTER_ERROR
        log.warning("cache unavailable, using the database: %s", type(e).__name__)

    @staticmethod
    def _key(event_id: str) -> str:
        return f"catalog:event:{event_id}"

    def get(self, event_id: str) -> dict | None:
        if not self.active:
            return None
        try:
            entry = self._redis.get(self._key(event_id))
        except redis.RedisError as e:
            self._failed(e)
            return None
        return json.loads(entry.split("|", 1)[1]) if entry else None

    def put(self, event: dict) -> None:
        """Called after a miss and after every change, so readers see a change at once.

        If Redis cannot be reached during a change, the old entry lives on until its TTL ends.
        """
        if not self.active:
            return
        ttl = self._ttl + random.randint(0, self._ttl // 10)  # entries stored together do not expire together
        try:
            self._redis.eval(SET_IF_NEWER, 1, self._key(event["id"]), event["version"], json.dumps(event), ttl)
        except redis.RedisError as e:
            self._failed(e)


@lru_cache
def get_cache() -> EventCache:
    s = get_settings()
    client = redis.Redis.from_url(s.redis_url, decode_responses=True, socket_timeout=0.25,
                                  socket_connect_timeout=0.25, max_connections=50)
    return EventCache(client, s.cache_ttl_seconds, s.cache_enabled)
