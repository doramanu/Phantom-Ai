import json

from harness import check, instead
from markdown_it import MarkdownIt
from markdown_it.token import Token
from markdown_it.tree import SyntaxTreeNode

TEXT = """
# Header

Here's some *text* and an ![image](image.png)

1. a **list**

> a *quote*
"""


def tokens():
    return MarkdownIt("commonmark").parse(TEXT)


def given_to_the_filter():
    """The first arguments that a filter gets, and which entries it kept."""
    seen = []

    def only_the_tag(first, value):
        seen.append(first)
        return getattr(first, "name", first) == "tag"

    kept = Token("paragraph_open", "p", 1).as_dict(filter=only_the_tag)
    return seen, kept


@check("filter-gets-attribute")
def filter_gets_attribute():
    seen, kept = given_to_the_filter()
    kinds = {f"{type(a).__module__}.{type(a).__name__}" for a in seen}
    return (
        kinds <= {"attr._make.Attribute", "attr.Attribute"}
        and {"type", "tag", "nesting"} <= {a.name for a in seen}
        and kept == {"tag": "p"}
    )


@instead("filter-gets-attribute")
def filter_gets_the_name():
    seen, kept = given_to_the_filter()
    return (
        all(type(a) is str for a in seen)
        and {"type", "tag", "nesting"} <= set(seen)
        and kept == {"tag": "p"}
    )


@check("nest-tokens")
def nest_tokens_nests():
    from markdown_it.token import NestedTokens, nest_tokens

    stream = tokens()
    nested = nest_tokens(stream)
    heading = nested[0]
    return (
        len(nested) == 4
        and all(isinstance(n, NestedTokens) for n in nested)
        and (heading.opening, heading.closing) == (stream[0], stream[2])
        and [c.type for c in heading.children] == ["inline"]
        and isinstance(nested[2].children[0], NestedTokens)
    )


@instead("nest-tokens")
def nest_tokens_is_gone():
    for name in ("nest_tokens", "NestedTokens"):
        try:
            exec(f"from markdown_it.token import {name}", {})
        except ImportError as error:
            if f"cannot import name '{name}'" not in str(error):
                return False
        else:
            return False
    return True


@check("same-class")
def same_class():
    stream = MarkdownIt("commonmark").parse("\nsome *text*\n\n- a list")
    made = Token("paragraph_open", "p", 1, block=True, map=[1, 2])
    everything = [*stream, *(c for t in stream for c in t.children or [])]
    return {type(t) for t in everything} == {Token} and made == stream[0]


def paragraph():
    return MarkdownIt("commonmark").parse("some *text* ![a](b.png)")[1]


@check("token-to-dictionary")
def token_to_dictionary():
    as_dict = paragraph().as_dict()
    again = json.loads(json.dumps(as_dict))
    return (
        type(as_dict) is dict
        and again == as_dict
        and as_dict["type"] == "inline"
        and [c["type"] for c in as_dict["children"]][:2] == ["text", "em_open"]
    )


@check("token-from-dictionary")
def token_from_dictionary():
    token = paragraph()
    again = Token.from_dict(token.as_dict())
    return isinstance(again, Token) and again == token and again is not token


@check("inline-children")
def inline_children():
    inline = [t for t in tokens() if t.type == "inline"]
    return (
        len(inline) == 4
        and [c.type for c in inline[2].children][:4]
        == ["text", "strong_open", "text", "strong_close"]
        and all(not t.children for t in tokens() if t.type != "inline")
    )


@check("nesting-sums-to-zero")
def nesting_sums_to_zero():
    values = [t.nesting for t in tokens()]
    return sum(values) == 0 and {1, -1} <= set(values)


@check("syntax-tree")
def syntax_tree():
    root = SyntaxTreeNode(tokens())
    kinds = [n.type for n in root.children]
    heading = root.children[0]
    return (
        kinds == ["heading", "paragraph", "ordered_list", "blockquote"]
        and (heading.nester_tokens.opening.type, heading.nester_tokens.closing.type)
        == ("heading_open", "heading_close")
        and [n.type for n in heading.children] == ["inline"]
    )
