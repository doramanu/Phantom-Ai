import collections.abc as abc
import typing

import cattrs
from harness import check, instead


def made(kind):
    return cattrs.structure(["1", "2", "2"], kind)


@check("abstract-set")
def abstract_set():
    return type(made(abc.Set[int])) is set


@instead("abstract-set")
def abstract_set_is_frozen():
    return (
        made(abc.Set[int]) == frozenset({1, 2})
        and type(made(abc.Set[int])) is frozenset
    )


@check("mutable-set")
def mutable_set():
    return type(made(abc.MutableSet[int])) is set


@check("typing-set")
def typing_set():
    return type(made(set[int])) is set


@check("frozenset")
def frozen():
    return type(made(frozenset[int])) is frozenset


@check("only-frozenset")
def only_frozenset():
    others = (set[int], abc.Set[int], abc.MutableSet[int])
    return frozen() and all(type(made(kind)) is set for kind in others)


@instead("only-frozenset")
def another_type_is_frozen():
    return type(made(abc.Set[int])) is frozenset


@check("sets-to-lists")
def sets_to_lists():
    c = cattrs.Converter(unstruct_collection_overrides={abc.Set: list})
    return c.unstructure({1}) == [1] and c.unstructure(frozenset({1})) == [1]


@check("any-iterable")
def any_iterable():
    return cattrs.structure((n for n in (1, 2)), set[int]) == {1, 2}


@check("sequence-list")
def sequence_list():
    return made(typing.Sequence[int]) == [1, 2, 2]
