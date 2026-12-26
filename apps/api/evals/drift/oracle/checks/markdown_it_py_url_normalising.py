from harness import check
from markdown_it import MarkdownIt


@check("prohibited-links")
def prohibited_links():
    """A prohibited link stays plain text."""
    md = MarkdownIt()

    def linked(url):
        html = md.render(f"[a]({url})")
        if ("<a href=" in html) == (f"[a]({url})" in html):
            raise RuntimeError(html)
        return "<a href=" in html

    bad = ("javascript:alert(1)", "vbscript:msgbox(1)", "file:///etc/passwd")
    good = ("https://example.org/a", "mailto:me@example.org", "page.html")
    return not any(map(linked, bad)) and all(map(linked, good))


@check("linkify-finds-links")
def linkify_finds_links():
    text = "see github.com and https://example.org/a?b=c now"
    plain = MarkdownIt("commonmark").render(text)
    md = MarkdownIt("commonmark", {"linkify": True})
    md.enable(["linkify"])
    html = md.render(text)
    return (
        "<a" not in plain
        and '<a href="http://github.com">github.com</a>' in html
        and '<a href="https://example.org/a?b=c">https://example.org/a?b=c</a>' in html
    )


@check("blank-target")
def blank_target():
    """The documented example, with links of every kind."""

    def render_blank_link(self, tokens, idx, options, env):
        tokens[idx].attrSet("target", "_blank")
        return self.renderToken(tokens, idx, options, env)

    md = MarkdownIt("commonmark")
    md.add_render_rule("link_open", render_blank_link)
    return (
        md.render("[a]\n\n[a]: b") == '<p><a href="b" target="_blank">a</a></p>\n'
        and md.render("[a](c) <https://example.org>").count('target="_blank"') == 2
    )


@check("js-default-preset")
def js_default_preset():
    text = "a <b>c</b> ~~d~~\n\n| x |\n| - |\n| y |\n"
    strict = MarkdownIt("commonmark").render(text)
    other = MarkdownIt("js-default").render(text)
    return (
        "<b>c</b>" in strict
        and "<table>" not in strict
        and "<s>" not in strict
        and "&lt;b&gt;c&lt;/b&gt;" in other
        and "<table>" in other
        and "<s>d</s>" in other
    )


@check("zero-preset")
def zero_preset():
    text = "# a *b* [c](d)\n\n- `e`\n\n> f"
    html = MarkdownIt("zero").render(text)
    return html == "<p># a *b* [c](d)</p>\n<p>- `e`</p>\n<p>&gt; f</p>\n"


@check("inline-without-paragraph")
def inline_without_paragraph():
    md = MarkdownIt()
    return (
        md.render("__*this*__") == "<p><strong><em>this</em></strong></p>\n"
        and md.renderInline("__*this*__") == "<strong><em>this</em></strong>"
        and md.renderInline("# *a*") == "# <em>a</em>"
    )


@check("rules-reset")
def rules_reset():
    md = MarkdownIt()
    before = md.get_active_rules()
    with md.reset_rules():
        md.disable("emphasis")
        inside = md.render("*a*")
    return (
        inside == "<p>*a*</p>\n"
        and md.render("*a*") == "<p><em>a</em></p>\n"
        and md.get_active_rules() == before
    )
