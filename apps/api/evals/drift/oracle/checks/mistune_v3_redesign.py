import mistune
from harness import check, instead

HELLO = "hello **world**"


@check("ast-renderer")
def ast_renderer():
    (block,) = mistune.create_markdown(renderer=mistune.AstRenderer())(HELLO)
    return block["type"] == "paragraph" and block["children"][1]["type"] == "strong"


@instead("ast-renderer")
def no_ast_renderer():
    try:
        _ = mistune.AstRenderer
    except AttributeError:
        # The tokens now come without any renderer.
        (block,) = mistune.create_markdown(renderer=None)(HELLO)
        return block["type"] == "paragraph"
    return False


@check("ast-string")
def ast_string():
    (block,) = mistune.create_markdown(renderer="ast")(HELLO)
    return block["type"] == "paragraph" and block["children"][1]["type"] == "strong"


@instead("ast-string")
def ast_string_is_called_as_a_renderer():
    md = mistune.create_markdown(renderer="ast")
    try:
        md(HELLO)
    except TypeError as exc:
        # Only renderer=None gives the tokens.
        (block,) = mistune.create_markdown(renderer=None)(HELLO)
        return (
            "'str' object is not callable" in str(exc) and block["type"] == "paragraph"
        )
    return False


WARNING = ".. warning::\n\n   look *out*\n"


@check("admonition-plugin")
def admonition_plugin():
    from mistune.directives import Admonition

    html = mistune.create_markdown(plugins=[Admonition()])(WARNING)
    return '<section class="admonition warning">' in html and "<em>out</em>" in html


@instead("admonition-plugin")
def admonition_needs_a_wrapper():
    from mistune.directives import Admonition, RSTDirective

    try:
        mistune.create_markdown(plugins=[Admonition()])
    except TypeError:
        html = mistune.create_markdown(plugins=[RSTDirective([Admonition()])])(WARNING)
        return '<section class="admonition warning">' in html
    return False


TOC = "First.\n\n.. toc::\n\n# H1 title\n\n## H2 title\n"


def toc_is_in_place(plugin):
    html = mistune.create_markdown(plugins=[plugin])(TOC)
    places = [html.index(p) for p in ("First.", 'href="#', "<h1")]
    return places == sorted(places)


@check("toc-plugin")
def toc_plugin():
    from mistune.directives import DirectiveToc

    return toc_is_in_place(DirectiveToc())


@instead("toc-plugin")
def toc_has_a_new_name():
    try:
        from mistune.directives import DirectiveToc  # noqa: F401
    except ImportError:
        from mistune.directives import RSTDirective, TableOfContents

        return toc_is_in_place(RSTDirective([TableOfContents()]))
    return False


def link_call():
    """How the parser calls the link method of a custom renderer."""
    calls = []

    class Renderer(mistune.HTMLRenderer):
        def link(self, *args, **kwargs):
            calls.append((args, kwargs))
            return ""

    mistune.create_markdown(renderer=Renderer())('[words](/there "title")')
    (call,) = calls
    return call


@check("link-method")
def link_method():
    def link(link, text=None, title=None):
        return link, text, title

    args, kwargs = link_call()
    try:
        return link(*args, **kwargs) == ("/there", "words", "title")
    except TypeError:
        return False


@instead("link-method")
def link_method_gets_text_first():
    return link_call() == (("words",), {"url": "/there", "title": "title"})


@check("escaped-default")
def escaped_default():
    html = mistune.create_markdown()("<div>hello</div>\n\n~~s~~")
    return "&lt;div&gt;hello&lt;/div&gt;" in html and "<p>~~s~~</p>" in html


@check("html-features")
def html_features():
    text = "~~s~~ <b>x</b> note[^1]\n\na | b\n--|--\n1 | 2\n\n[^1]: explain\n"
    html = mistune.html(text)
    parts = ("<del>s</del>", "<b>x</b>", 'class="footnotes"', "<table>")
    return all(part in html for part in parts)


@check("url-not-default")
def url_not_default():
    text = "For instance, https://typlog.com/"
    link = '<a href="https://typlog.com/">https://typlog.com/</a>'
    enabled = mistune.create_markdown(plugins=["url"])
    return "<a" not in mistune.html(text) and link in enabled(text)
