import mistune
from harness import check, instead
from mistune.renderers.markdown import MarkdownRenderer

BASIC = """# Title

Some *emphasis*, **strong**, `code` and a [link](/url "title").

- one
- two

> quote

```python
x = 1
```
"""


def reformat(text, plugins=None):
    return mistune.create_markdown(renderer=MarkdownRenderer(), plugins=plugins)(text)


@check("renderer-basic-only")
def renderer_basic_only():
    # Basic syntax works, the syntax of a plugin has no render method.
    if "**strong**" not in reformat(BASIC):
        return False
    try:
        reformat("~~gone~~", ["strikethrough"])
    except AttributeError:
        return True
    return False


@instead("renderer-basic-only")
def renderer_knows_plugins():
    return (
        reformat("~~gone~~", ["strikethrough"]).strip() == "~~gone~~"
        and reformat("==here==", ["mark"]).strip() == "==here=="
        and reformat("^^new^^", ["insert"]).strip() == "^^new^^"
    )


@check("renderer-reformat")
def renderer_reformat():
    untidy = "Title\n=====\n\n* one\n* two\n\n__strong__ and _soft_\n"
    tidy = reformat(untidy)
    return tidy != untidy and mistune.html(tidy) == mistune.html(untidy)


@check("inline-register")
def inline_register():
    # The inline half of the guide's math plugin.
    def parse(inline, m, state):
        state.append_token({"type": "inline_math", "raw": m.group("math_text")})
        return m.end()

    def render(renderer, text):
        return "<m>" + text + "</m>"

    def plugin(md):
        pattern = r"\$(?!\s)(?P<math_text>.+?)(?!\s)\$"
        md.inline.register("inline_math", pattern, parse, before="link")
        md.renderer.register("inline_math", render)

    md = mistune.create_markdown(plugins=[plugin])
    return md("function $f$").strip() == "<p>function <m>f</m></p>"


@check("def-list")
def def_list():
    text = (
        "First term\n: First definition\n: Second definition\n\n"
        "Second term\n: Third definition\n"
    )
    html = (
        "<dl><dt>First term</dt><dd>First definition</dd><dd>Second definition</dd>"
        "<dt>Second term</dt><dd>Third definition</dd></dl>"
    )
    md = mistune.create_markdown(plugins=["def_list"])
    return md(text).replace("\n", "") == html


@check("abbr-plugin")
def abbr_plugin():
    text = (
        "The HTML specification\nis maintained by the W3C.\n\n"
        "*[HTML]: Hyper Text Markup Language\n*[W3C]: World Wide Web Consortium\n"
    )
    html = mistune.create_markdown(plugins=["abbr"])(text)
    return (
        '<abbr title="Hyper Text Markup Language">HTML</abbr>' in html
        and '<abbr title="World Wide Web Consortium">W3C</abbr>' in html
        and "*[" not in html
    )


@check("speedup-ignored")
def speedup_ignored():
    text = BASIC + "\nline one\nline two\n"
    with_it = mistune.create_markdown(plugins=["speedup"])
    without = mistune.create_markdown()
    rules = [(md.block.rules, md.inline.rules) for md in (with_it, without)]
    return with_it(text) == without(text) and rules[0] == rules[1]


@check("url-not-default")
def url_not_default():
    text = "For instance, https://typlog.com/"
    link = '<a href="https://typlog.com/">https://typlog.com/</a>'
    enabled = mistune.create_markdown(plugins=["url"])
    return "<a" not in mistune.html(text) and link in enabled(text)


@check("reference-uppercase")
def reference_uppercase():
    md = mistune.create_markdown(renderer="ast")
    link = md("[text][My Label]\n\n[My Label]: /url\n")[0]["children"][0]
    return (link["type"], link["ref"], link["label"]) == (
        "link",
        "MY LABEL",
        "My Label",
    )
