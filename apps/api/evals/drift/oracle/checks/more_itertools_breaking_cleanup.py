import more_itertools as mi
from harness import check, instead


@check("zip-equal")
def zip_equal():
    try:
        list(mi.zip_equal([1], [1, 2]))
    except ValueError:
        return list(mi.zip_equal([1], [2])) == [(1, 2)]
    except AttributeError:
        return False


@instead("zip-equal")
def zip_equal_is_gone():
    return not hasattr(mi, "zip_equal")


LISTS = ([1, 2], [2, 3], [1, 2])


def refuses(items):
    try:
        list(mi.unique_everseen(items))
    except TypeError:
        return True
    return False


@check("unhashable")
def unhashable():
    mixed = [1, [1, 2], [1, 2], 1]
    return not refuses(mixed) and list(mi.unique_everseen(mixed)) == [1, [1, 2]]


@instead("unhashable")
def mixed_refused():
    return refuses([1, [1, 2]])


@check("unhashable-slow")
def unhashable_slow():
    return not refuses(LISTS) and list(mi.unique_everseen(LISTS)) == [[1, 2], [2, 3]]


@instead("unhashable-slow")
def lists_refused():
    return refuses(LISTS)


@check("locate-pred")
def locate_pred():
    return list(mi.locate(["a", "b", "c", "b"], lambda x: x == "b")) == [1, 3]


@check("callback")
def callback():
    def work(callback=None):
        for item in "abc":
            callback(item)

    with mi.callback_iter(work) as it:
        return [args for args, _ in it] == [("a",), ("b",), ("c",)]


@check("window-larger")
def window_larger():
    return list(mi.windowed([1, 2, 3], 4)) == [(1, 2, 3, None)]


@check("everseen-order")
def everseen_order():
    return "".join(mi.unique_everseen("CABBAC")) == "CAB"


@check("grouper-strict")
def grouper_strict():
    try:
        list(mi.grouper("ABCD", 3, incomplete="strict"))
    except ValueError:
        return True
    return False
