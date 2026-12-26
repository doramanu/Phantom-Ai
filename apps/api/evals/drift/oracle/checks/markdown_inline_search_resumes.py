import xml.etree.ElementTree as etree

import markdown
from harness import check, skip
from markdown.extensions import Extension
from markdown.inlinepatterns import InlineProcessor

STRIKE = r"--(.*?)--"


def convert(text, processor):
    class Added(Extension):
        def extendMarkdown(self, md):
            md.inlinePatterns.register(processor(STRIKE, md), "del", 175)

    return markdown.markdown(text, extensions=[Added()])


class Strike(InlineProcessor):
    def handleMatch(self, m, data):
        el = etree.Element("del")
        el.text = m.group(1)
        return el, m.start(0), m.end(0)


@check("abbr-turn-off")
def abbr_turn_off():
    from markdown.extensions.abbr import AbbrExtension

    def page(ending):
        glossary = {"HTML": "Hyper Text", "CSS": "Style Sheets"}
        return markdown.markdown(
            "HTML and CSS" + ending, extensions=[AbbrExtension(glossary=glossary)]
        )

    css = '<abbr title="Style Sheets">CSS</abbr>'
    before = f'<p><abbr title="Hyper Text">HTML</abbr> and {css}</p>'
    after = f"<p>HTML and {css}</p>"
    return page("") == before and all(
        page(f"\n\n*[HTML]: {empty}") == after for empty in ("''", '""')
    )


@check("second-call-data")
def second_call_data():
    seen = []

    class Recording(Strike):
        def handleMatch(self, m, data):
            seen.append((m.group(0), data))
            return super().handleMatch(m, data)

    convert(
        "First line of the block.\nThis is --strike one--.\n"
        "This is --strike two--.\nEnd of the block.",
        Recording,
    )
    # The guide wraps the placeholder in these two invisible characters too.
    return seen[1] == (
        "--strike two--",
        "First line of the block.\nThis is \x02klzzwxh:0000\x03.\n"
        "This is --strike two--.\nEnd of the block.",
    )


@check("none-boundaries")
def none_boundaries():
    calls = []

    class Refusing(Strike):
        def handleMatch(self, m, data):
            calls.append(m.group(0))
            return etree.Element("del"), None, None

    text = "This is --strike one-- here."
    return (
        convert(text, Refusing) == f"<p>{text}</p>"
        and "--strike one--" in calls
        and "<del>strike one</del>" in convert(text, Strike)
    )


@check("block-level-list")
def block_level_list():
    def page(*added):
        md = markdown.Markdown()
        md.block_level_elements.extend(added)
        return md.convert("<custom>\n*word*\n</custom>")

    # The content of a block-level element is left alone and gets no paragraph.
    return (
        page("custom") == "<custom>\n*word*\n</custom>"
        and page() == "<p><custom>\n<em>word</em>\n</custom></p>"
    )


@check("abbr-backslash")
def abbr_backslash():
    def page(name):
        return markdown.markdown(
            f"The {name} word.\n\n*[{name}]: Long title", extensions=["abbr"]
        )

    return "<abbr" not in page("HT\\ML") and "<abbr" in page("HTML")


@check("nested-without-attribute")
def nested_without_attribute():
    def page(attribute):
        return markdown.markdown(
            f'<div{attribute}>\n*outer*\n\n<div markdown="1">\n*inner*\n</div>\n\n</div>',
            extensions=["md_in_html"],
        )

    ignored, parsed = page(""), page(' markdown="1"')
    return (
        "*outer*" in ignored
        and "*inner*" in ignored
        and "<em>inner</em>" in parsed
        and "<em>outer</em>" in parsed
    )


@check("key-value-overrides")
def key_value_overrides():
    html = markdown.markdown(
        'Text.\n{: #id1 .class1 id=id2 class="class2 class3" .class4 }',
        extensions=["attr_list"],
    )
    made = etree.fromstring(html).attrib
    return made == {"id": "id2", "class": "class2 class3 class4"}


skip(
    "block-level-list",
    "The new text of this passage was seen before the statement was chosen",
)
