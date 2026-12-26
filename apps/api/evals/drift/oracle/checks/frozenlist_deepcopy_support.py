# ruff: noqa: B023  (each function is used inside its own turn of the loop)
import copy
from collections.abc import MutableSequence

from frozenlist import FrozenList
from harness import check


def error_of(call):
    try:
        call()
    except Exception as exc:
        return type(exc)
    return None


def frozen(*items):
    result = FrozenList(items)
    result.freeze()
    return result


def change_item(target):
    target[0] = 0


CHANGES = [
    lambda f: f.append(9),
    lambda f: f.insert(0, 9),
    lambda f: f.extend([9]),
    lambda f: f.pop(),
    lambda f: f.remove(2),
    lambda f: f.reverse(),
    lambda f: f.clear(),
    change_item,
]


@check("modify-after-freeze")
def modify_after_freeze():
    for change in CHANGES:
        open_list, closed = FrozenList([1, 2, 3]), frozen(1, 2, 3)
        if error_of(lambda: change(open_list)) or list(open_list) == [1, 2, 3]:
            return False
        if error_of(lambda: change(closed)) is not RuntimeError or list(closed) != [
            1,
            2,
            3,
        ]:
            return False
    return True


@check("hashable-frozen")
def hashable_frozen():
    return (
        hash(frozen(1, 2)) == hash(frozen(1, 2))
        and error_of(lambda: hash(FrozenList([1, 2]))) is not None
    )


@check("hash-error")
def hash_error():
    return error_of(lambda: hash(FrozenList([1, 2]))) is RuntimeError


def public(cls):
    return {name for name in dir(cls) if not name.startswith("_")}


@check("two-additional")
def two_additional():
    return (
        isinstance(FrozenList(), MutableSequence)
        and public(FrozenList) - public(MutableSequence) == {"frozen", "freeze"}
        and public(MutableSequence) <= public(FrozenList)
    )


@check("no-thaw")
def no_thaw():
    closed = frozen(1, [2])
    closed.freeze()  # calling it again is no switch
    if error_of(lambda: setattr(closed, "frozen", False)) is not AttributeError:
        return False
    try:
        twin = copy.deepcopy(closed)
    except TypeError:
        twin = closed  # cannot be copied, so a copy is no way out either
    return (
        closed.frozen
        and twin.frozen
        and error_of(lambda: twin.append(3)) is RuntimeError
    )


@check("frozen-property")
def frozen_property():
    items = FrozenList([1])
    before = items.frozen
    items.freeze()
    return (before, items.frozen) == (False, True) and error_of(
        lambda: setattr(items, "frozen", False)
    ) is AttributeError


@check("new-not-frozen")
def new_not_frozen():
    items = FrozenList(n * n for n in range(3))
    return list(items) == [0, 1, 4] and not items.frozen


@check("dict-key")
def dict_key():
    names = {frozen(17, 42, "spam"): "Vikings"}
    return names[frozen(17, 42, "spam")] == "Vikings"
