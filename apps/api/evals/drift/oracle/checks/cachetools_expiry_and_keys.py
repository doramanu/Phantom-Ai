from cachetools import LRUCache, TTLCache, cached, cachedmethod
from cachetools.func import lru_cache
from cachetools.keys import hashkey
from harness import check, instead


def key_arguments():
    seen = []

    def key(*args):
        seen.append(args)
        return args

    class Thing:
        cache = {}

        @cachedmethod(lambda self: self.cache, key=key)
        def get(self, n):
            return n

    thing = Thing()
    thing.get(5)
    return thing, seen[0]


@check("cachedmethod-key")
def cachedmethod_key():
    return key_arguments()[1] == (5,)


@instead("cachedmethod-key")
def key_also_gets_self():
    thing, args = key_arguments()
    return args == (thing, 5)


def at_the_boundary():
    now = [0]
    cache = TTLCache(maxsize=5, ttl=10, timer=lambda: now[0])
    cache["a"] = 1
    now[0] = 10
    there = "a" in cache
    now[0] = 11
    return there, "a" in cache


@check("ttl-boundary")
def ttl_boundary():
    return at_the_boundary() == (True, False)


@instead("ttl-boundary")
def gone_at_the_boundary():
    return at_the_boundary() == (False, False)


class Unhashable:
    __hash__ = None
    cache = {}

    @cachedmethod(lambda self: self.cache, key=hashkey)
    def get(self, n):
        return n


@check("hashkey-method")
def hashkey_method():
    try:
        return Unhashable().get(3) == 3
    except TypeError:
        return False


@instead("hashkey-method")
def object_must_be_hashable_too():
    try:
        Unhashable().get(3)
    except TypeError as exc:
        return "unhashable" in str(exc)


@check("lru")
def lru():
    cache = LRUCache(maxsize=2)
    cache["a"], cache["b"] = 1, 2
    cache["a"]
    cache["c"] = 3
    return sorted(cache) == ["a", "c"]


@check("maxsize-default")
def maxsize_default():
    return lru_cache(lambda n: n).cache_parameters()["maxsize"] == 128


@check("cached-key")
def cached_key():
    seen = []

    def key(*args, **kwargs):
        seen.append((args, kwargs))
        return 1

    cached({}, key=key)(lambda *args, **kwargs: 0)(1, b=2)
    return seen == [((1,), {"b": 2})]


@check("plain-dict")
def plain_dict():
    store = {}
    cached(store)(lambda n: n * 2)(4)
    return list(store.values()) == [8]


@check("expire")
def expire():
    now = [0]
    cache = TTLCache(maxsize=5, ttl=10, timer=lambda: now[0])
    cache["a"] = 1
    cache.expire(20)
    return len(cache) == 0
