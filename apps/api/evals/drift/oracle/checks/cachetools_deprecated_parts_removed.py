import threading

from cachetools import LRUCache, cached, cachedmethod
from harness import check, instead


def fails(fn):
    try:
        fn()
    except (TypeError, AttributeError):
        return True
    return False


def use_none():
    return cached(cache=None)(lambda n: n + 1)(1)


@check("cache-none")
def cache_none():
    return not fails(use_none) and use_none() == 2


@instead("cache-none")
def cache_none_refused():
    return fails(use_none)


class Slim:
    __slots__ = ("store",)

    def __init__(self):
        self.store = {}

    @cachedmethod(lambda self: self.store)
    def double(self, n):
        return n * 2


@check("slots")
def slots():
    return not fails(lambda: Slim().double(2)) and Slim().double(2) == 4


@instead("slots")
def slots_refused():
    return fails(lambda: Slim().double(2))


def use_classmethod():
    class Thing:
        store = {}

        @classmethod
        @cachedmethod(lambda cls: cls.store)
        def double(cls, n):
            return n * 2

    return Thing.double(2)


@check("classmethod")
def with_classmethod():
    return not fails(use_classmethod) and use_classmethod() == 4


@instead("classmethod")
def classmethod_refused():
    return fails(use_classmethod)


@check("info")
def info():
    double = cached(LRUCache(maxsize=32), info=True)(lambda n: n * 2)
    double(1), double(1)
    seen = double.cache_info()
    return (seen.hits, seen.misses, seen.maxsize, seen.currsize) == (1, 1, 32, 1)


@check("cache-clear")
def cache_clear():
    store = {}
    double = cached(store, lock=threading.Lock())(lambda n: n * 2)
    double(1)
    filled = len(store)
    double.cache_clear()
    return (filled, len(store)) == (1, 0)


@check("attributes")
def attributes():
    store = {}
    double = cached(store)(lambda n: n * 2)
    double(4)
    return double.cache is store and store[double.cache_key(4)] == 8


@check("method-lock")
def method_lock():
    asked = []

    class Thing:
        def __init__(self):
            self.store, self.guard = {}, threading.Lock()

        @cachedmethod(
            lambda self: asked.append(self) or self.store,
            lock=lambda self: asked.append(self) or self.guard,
        )
        def double(self, n):
            return n * 2

    thing = Thing()
    return thing.double(2) == 4 and len(asked) >= 2 and all(a is thing for a in asked)
