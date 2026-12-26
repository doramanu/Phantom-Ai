import yarl
from harness import check
from yarl import URL


def joined(base, other):
    return str(URL(base).join(URL(other)))


@check("join-relative")
def join_relative():
    base = "http://example.com/path/index.html"
    return (
        joined(base, "page.html") == "http://example.com/path/page.html"
        and joined(base, "/page.html") == "http://example.com/page.html"
        and joined(base, "?q=1") == "http://example.com/path/index.html?q=1"
        and joined("http://example.com", "page.html") == "http://example.com/page.html"
    )


@check("join-absolute")
def join_absolute():
    base = "http://example.com/path/index.html"
    return (
        joined(base, "//python.org/page.html") == "http://python.org/page.html"
        and joined(base, "https://python.org/page.html")
        == "https://python.org/page.html"
        and joined("http://example.com", "//python.org/page.html")
        == "http://python.org/page.html"
    )


@check("only-class")
def only_class():
    public = {name: getattr(yarl, name) for name in yarl.__all__}
    return [n for n, value in public.items() if isinstance(value, type)] == ["URL"]


def refused(method):
    try:
        method({"a": True})
    except TypeError:
        return True
    return False


@check("query-bool")
def query_bool():
    url = URL("http://example.com/")
    return (
        refused(url.with_query)
        and refused(url.update_query)
        and str(url.with_query({"a": 1})) == "http://example.com/?a=1"
    )


@check("update-query")
def update_query():
    url = URL("http://example.com/path?a=b")
    return (
        str(url.update_query({"c": "d"})) == "http://example.com/path?a=b&c=d"
        and str(url.with_query({"c": "d"})) == "http://example.com/path?c=d"
    )


@check("port-fallback")
def port_fallback():
    plain, named = URL("https://example.com"), URL("https://example.com:8080")
    return (plain.port, plain.explicit_port) == (443, None) and (
        named.port,
        named.explicit_port,
    ) == (8080, 8080)


@check("cache-keys")
def cache_keys():
    info = yarl.cache_info()
    return set(info) == {"idna_encode", "idna_decode", "ip_address"} and all(
        type(value).__name__ == "CacheInfo" for value in info.values()
    )
