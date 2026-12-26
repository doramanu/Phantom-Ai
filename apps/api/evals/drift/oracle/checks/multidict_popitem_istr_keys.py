from harness import check
from multidict import CIMultiDict, CIMultiDictProxy, MultiDict, MultiDictProxy, istr

PAIRS = [("a", 1), ("b", 2), ("a", 3)]


def raises(error, fn, *args):
    try:
        fn(*args)
    except error:
        return True
    return False


@check("popitem-empty")
def popitem_empty():
    d = MultiDict(PAIRS)
    taken = []
    while d:
        size = len(d)
        taken.append(d.popitem())
        if len(d) != size - 1:
            return False
    return sorted(taken) == sorted(PAIRS) and raises(KeyError, d.popitem)


@check("ci-comparisons")
def ci_comparisons():
    d = CIMultiDict(a="val")
    d["B"] = "new"
    d.add("A", "second")
    exact = MultiDict(a="val")
    return (
        "A" in d
        and d["A"] == d["a"] == "val"
        and d["b"] == "new"
        and d.getall("a") == d.getall("A") == ["val", "second"]
        and "A" not in exact
        and "a" in exact
    )


@check("keys-are-strings")
def keys_are_strings():
    dicts = [
        MultiDict(PAIRS),
        CIMultiDict(PAIRS),
        CIMultiDict([(istr("Key"), 1), ("Other", 2)]),
        CIMultiDictProxy(CIMultiDict(PAIRS)),
    ]
    return all(isinstance(key, str) for d in dicts for key in d) and all(
        raises(TypeError, kind([]).add, key, 1)
        for kind in (MultiDict, CIMultiDict)
        for key in (1, b"a", None)
    )


@check("keys-with-duplicates")
def keys_with_duplicates():
    view = MultiDict(PAIRS).keys()
    return list(view) == ["a", "b", "a"] and len(view) == 3


@check("proxy-dynamic")
def proxy_dynamic():
    d = MultiDict(PAIRS)
    proxy = MultiDictProxy(d)
    before = "c" in proxy, len(proxy)
    d["c"] = 4
    del d["a"]
    return before == (False, 3) and list(proxy.items()) == [("b", 2), ("c", 4)]


@check("setitem-replaces")
def setitem_replaces():
    d = MultiDict(PAIRS)
    d["a"] = 9
    return d.getall("a") == [9] and d["b"] == 2 and len(d) == 2


@check("proxy-type-error")
def proxy_type_error():
    CIMultiDictProxy(CIMultiDict(PAIRS))
    return raises(TypeError, CIMultiDictProxy, MultiDict(PAIRS)) and raises(
        TypeError, CIMultiDictProxy, {"a": 1}
    )


@check("popall-order")
def popall_order():
    d = MultiDict(PAIRS)
    values = d.popall("a")
    return type(values) is list and values == [1, 3] and list(d.items()) == [("b", 2)]
