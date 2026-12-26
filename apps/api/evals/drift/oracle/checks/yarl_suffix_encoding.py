from harness import check
from multidict import MultiDictProxy
from yarl import URL

FULL = URL("http://example.com/path/to.txt?arg=1#frag")


@check("suffix-replaced")
def suffix_replaced():
    return (
        str(FULL.with_suffix(".doc")) == "http://example.com/path/to.doc"
        and str(FULL) == "http://example.com/path/to.txt?arg=1#frag"
        and str(URL("http://example.com/path/to?arg#frag").with_suffix(".doc"))
        == "http://example.com/path/to.doc"
    )


@check("suffix-encoded")
def suffix_encoded():
    new = URL("http://example.com/path/to").with_suffix(".cуфікс")
    return (
        str(new) == "http://example.com/path/to.c%D1%83%D1%84%D1%96%D0%BA%D1%81"
        and new.name == "to.cуфікс"
    )


@check("suffix-keep")
def suffix_keep():
    base = "http://example.com/path/to.doc"
    return (
        str(FULL.with_suffix(".doc", keep_query=True)) == base + "?arg=1"
        and str(FULL.with_suffix(".doc", keep_fragment=True)) == base + "#frag"
    )


@check("query-decoded")
def query_decoded():
    query = URL("http://example.com/path?a1=x%20y&a2=b+c&ключ=знач").query
    empty = URL("http://example.com/path").query
    return (
        isinstance(query, MultiDictProxy)
        and list(query.items()) == [("a1", "x y"), ("a2", "b c"), ("ключ", "знач")]
        and isinstance(empty, MultiDictProxy)
        and len(empty) == 0
    )


@check("name-replaced")
def name_replaced():
    return str(FULL.with_name("new")) == "http://example.com/path/new"


@check("joinpath-encoded")
def joinpath_encoded():
    base = URL("http://example.com/path")
    return (
        str(base.joinpath("a%20b", encoded=True)) == "http://example.com/path/a%20b"
        and str(base.joinpath("a%20b")) == "http://example.com/path/a%2520b"
    )


@check("without-params")
def without_params():
    url = URL("http://example.com/path?a=1&b=2#frag")
    return (
        str(url.without_query_params("c", "d")) == str(url)
        and str(url.without_query_params("a")) == "http://example.com/path?b=2#frag"
    )
