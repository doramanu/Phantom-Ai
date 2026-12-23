import more_itertools as mi
from harness import check


@check("bucket-missing")
def bucket_missing():
    odd = mi.bucket(
        iter(range(1, 20, 2)), key=lambda x: x % 10, validator=lambda x: x % 2
    )
    return 2 not in odd and list(odd[2]) == [] and list(odd[3]) == [3, 13]


@check("max-count")
def max_count():
    sizes = [len(b) for b in mi.constrained_batches(["a"] * 5, 100, max_count=2)]
    return sizes == [2, 2, 1]


@check("one-too-short")
def one_too_short():
    try:
        mi.one([], too_short=IndexError("too few"))
    except IndexError:
        return True
    return False


@check("split-unlimited")
def split_unlimited():
    return len(list(mi.split_before("aXbXcXd", str.isupper))) == 4


@check("chain-strings")
def chain_strings():
    return list(mi.value_chain("12", b"34", ["56"])) == ["12", b"34", "56"]


@check("seekable-maxlen")
def seekable_maxlen():
    it = mi.seekable(iter(range(10)), maxlen=2)
    seen = [next(it) for _ in range(4)]
    it.seek(0)
    return seen == [0, 1, 2, 3] and next(it) == 2


@check("range-negative")
def range_negative():
    return list(mi.numeric_range(3, -1, -1.0)) == [3.0, 2.0, 1.0, 0.0]


@check("chunked-short")
def chunked_short():
    return list(mi.chunked([1, 2, 3, 4, 5], 3)) == [[1, 2, 3], [4, 5]]
