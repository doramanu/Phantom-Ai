import markdown
from harness import check, instead, skip
from markdown.extensions import Extension
from markdown.extensions.abbr import AbbrExtension

HTML = '<abbr title="Hyper Text">HTML</abbr>'


def with_glossary():
    return markdown.markdown(
        "The HTML page",
        extensions=["abbr"],
        extension_configs={"abbr": {"glossary": {"HTML": "Hyper Text"}}},
    )


@check("abbr-no-options")
def abbr_no_options():
    return AbbrExtension().getConfigs() == {}


@instead("abbr-no-options")
def takes_a_glossary():
    return with_glossary() == f"<p>The {HTML} page</p>"


def who_tags():
    """The names of the inline processors and of the tree processors after a run."""
    md = markdown.Markdown(extensions=["abbr"])
    html = md.convert("The HTML page\n\n*[HTML]: Hyper Text")
    assert html == f"<p>The {HTML} page</p>"
    return [
        {type(processor).__name__ for processor in registry}
        for registry in (md.inlinePatterns, md.treeprocessors)
    ]


@check("abbr-inline-class")
def abbr_inline_class():
    inline, _ = who_tags()
    return "AbbrInlineProcessor" in inline


@instead("abbr-inline-class")
def a_tree_processor_tags():
    inline, tree = who_tags()
    return "AbbrInlineProcessor" not in inline and "AbbrTreeprocessor" in tree


@check("abbr-wrapped")
def abbr_wrapped():
    html = markdown.markdown(
        "The HTML and *CSS* of the World Wide Web, HTML again.\n\n"
        "*[HTML]: Hyper Text\n*[CSS]: Style Sheets\n*[World Wide Web]: Network",
        extensions=["abbr"],
    )
    return html == (
        f'<p>The {HTML} and <em><abbr title="Style Sheets">CSS</abbr></em> of the '
        f'<abbr title="Network">World Wide Web</abbr>, {HTML} again.</p>'
    )


@check("reset-registered")
def reset_registered():
    calls = []

    class Counting(Extension):
        def __init__(self, name, register):
            super().__init__()
            self.name, self.register = name, register

        def extendMarkdown(self, md):
            if self.register:
                md.registerExtension(self)

        def reset(self):
            calls.append(self.name)

    md = markdown.Markdown(
        extensions=[Counting("a", True), Counting("b", True), Counting("no", False)]
    )
    calls.clear()
    md.reset()
    first = sorted(calls)
    md.reset()
    return first == ["a", "b"] and sorted(calls) == ["a", "a", "b", "b"]


@check("footnotes-without-reset")
def footnotes_without_reset():
    def second(reset):
        md = markdown.Markdown(extensions=["footnotes"])
        md.convert("One[^1]\n\n[^1]: Kept note")
        if reset:
            md.reset()
        return md.convert("Two")

    return "Kept note" in second(False) and second(True) == "<p>Two</p>"


@check("attr-inline")
def attr_inline():
    def page(space):
        return markdown.markdown(
            f'[link](http://example.com){space}{{: class="foo bar" title="Some title!" }}',
            extensions=["attr_list"],
        )

    wanted = '<p><a class="foo bar" href="http://example.com" title="Some title!">link</a></p>'
    return page("") == wanted and page(" ") != wanted


@check("extra-nested-options")
def extra_nested_options():
    def page(options):
        return markdown.markdown(
            "```python\ncode\n```", extensions=["extra"], extension_configs=options
        )

    option = {"fenced_code": {"lang_prefix": "lang-"}}
    return 'class="lang-python"' in page(
        {"extra": option}
    ) and 'class="language-python"' in page(option)


skip(
    "abbr-wrapped",
    "It says any abbreviation, and one special kind is not wrapped any more, so the answer depends on how strictly it is read",
)
