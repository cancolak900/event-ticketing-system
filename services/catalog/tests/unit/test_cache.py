import redis

from app.cache import EventCache


class DeadRedis:
    calls = 0

    def get(self, *_):
        self.calls += 1
        raise redis.ConnectionError("down")

    eval = get


def test_dead_redis_is_a_miss_and_is_not_asked_again_right_away():
    client = DeadRedis()
    cache = EventCache(client, ttl=60)
    assert cache.active
    assert cache.get("e1") is None
    assert not cache.active
    cache.put({"id": "e1", "version": 1})
    assert cache.get("e1") is None
    assert client.calls == 1


def test_disabled_cache_never_touches_redis():
    client = DeadRedis()
    cache = EventCache(client, ttl=60, enabled=False)
    cache.put({"id": "e1", "version": 1})
    assert cache.get("e1") is None and client.calls == 0
