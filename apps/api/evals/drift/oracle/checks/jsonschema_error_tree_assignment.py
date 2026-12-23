from harness import check
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ErrorTree, best_match

SCHEMA = {
    "type": "array",
    "items": {"type": "number", "enum": [1, 2, 3]},
    "minItems": 3,
}


def errors():
    return Draft202012Validator(SCHEMA).iter_errors(["spam", 2])


@check("set-item")
def set_item():
    tree, child = ErrorTree(errors()), ErrorTree()
    tree[1] = child
    return tree[1] is child and 1 in tree


@check("in-tree")
def in_tree():
    tree = ErrorTree(errors())
    return 0 in tree and 1 not in tree


@check("from-iterator")
def from_iterator():
    return ErrorTree(errors()).total_errors == 3


@check("errors-dict")
def errors_dict():
    found = ErrorTree(errors())[0].errors
    return sorted(found) == ["enum", "type"] and found["type"].validator == "type"


@check("root")
def root():
    return list(ErrorTree(errors()).errors) == ["minItems"]


@check("missing-index")
def missing_index():
    try:
        ErrorTree(errors())[7]
    except LookupError:
        return True
    return False


@check("best-match-none")
def best_match_none():
    return best_match(iter([])) is None and best_match(errors()) is not None
