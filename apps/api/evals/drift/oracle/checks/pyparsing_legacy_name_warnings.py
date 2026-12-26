import subprocess
import sys

import pyparsing as pp
from harness import check, clean_env, instead, says

# Old names (as in parsers written for pyparsing 2) and a mistake that
# pyparsing itself warns about.
OLD_STYLE = """
import pyparsing as pp

number = pp.Word(pp.nums)
print(pp.delimitedList(number).parseString("1,2").asList())
pp.Forward().set_results_name("empty")
"""


def warnings_with(*switches):
    """What this program writes to stderr when Python gets these switches."""
    done = subprocess.run(
        [sys.executable, *switches, "-c", OLD_STYLE],
        env=clean_env(),
        capture_output=True,
        text=True,
        timeout=60,
    )
    if done.returncode or "['1', '2']" not in done.stdout:
        raise RuntimeError(done.stderr)
    return done.stderr


@check("warnings-off-switch")
def no_warnings_left():
    return (
        "warn_name_set_on_empty_Forward" in warnings_with("-Wd")
        and warnings_with("-Wd", "-Wi:::pyparsing").strip() == ""
    )


@instead("warnings-off-switch")
def old_names_still_warn():
    left = warnings_with("-Wd", "-Wi:::pyparsing")
    return (
        "warn_name_set_on_empty_Forward" not in left
        and "DeprecationWarning: 'parseString' deprecated" in left
        and "DeprecationWarning: 'delimitedList' deprecated" in left
    )


@check("legacy-names-work")
def old_parser_runs():
    code = """
import pyparsing as pp

pp.ParserElement.setDefaultWhitespaceChars(" ")
number = pp.Word(pp.nums).setParseAction(lambda t: int(t[0])).setName("number")
key = pp.oneOf("one two", asKeyword=True).setResultsName("key")
names = pp.delimitedList(pp.Word(pp.alphas, bodyChars=pp.alphanums))
text = pp.QuotedString("'", escChar="\\\\", unquoteResults=False)
parser = key + number("count") + pp.Group(names)("names") + text + pp.restOfLine
result = parser.parseString("one 12 a1,b2 'x' end", parseAll=True)
sums = pp.infixNotation(number, [("+", 2, pp.opAssoc.LEFT)])
found = number.searchString("1 a 2", maxMatches=1).asList()
print(result.asList(), result.asDict()["count"], sums.parseString("1+2").asList(), found)
"""
    wanted = "['one', 12, ['a1', 'b2'], \"'x'\", ' end'] 12 [[1, '+', 2]] [[1]]"
    return says(code) == wanted


@check("custom-exception-message")
def own_message():
    code = """
import pyparsing as pp

def custom(exc):
    return f"{exc.lineno}:{exc.column} {exc.msg}"

def message():
    try:
        pp.Word(pp.nums).set_name("number").parse_string("x")
    except pp.ParseException as exc:
        return str(exc)

before = message()
pp.ParseBaseException.formatted_message = custom
print(before != message(), message())
"""
    return says(code) == "True 1:1 Expected number"


@check("delimited-list-suppresses")
def list_or_one_string():
    word = pp.Word(pp.alphas)

    def read(**options):
        expr = pp.DelimitedList(word, delim=options.pop("delim", ";"), **options)
        return expr.parse_string("aa;bb;cc", parse_all=True).as_list()

    quiet = pp.Suppress(";")
    return read() == read(delim=quiet) == ["aa", "bb", "cc"] and read(combine=True) == [
        "aa;bb;cc"
    ]


@check("nested-expr-default-content")
def words_between_brackets():
    found = pp.nested_expr("[", "]").parse_string("[ab, 1+2 [c  d] *]").as_list()
    return found == [["ab,", "1+2", ["c", "d"], "*"]]


@check("indented-block-own-stack")
def nested_blocks():
    name = pp.Word(pp.alphas)
    entry = pp.Forward()
    entry <<= pp.Group(name + pp.Opt(":" + pp.IndentedBlock(entry, recursive=True)))
    text = "a:\n  b:\n    c\n    d\n  e\nf\n"
    found = entry[1, ...].parse_string(text, parse_all=True).as_list()
    inner = ["b", ":", [["c"], ["d"]]]
    return found == [["a", ":", [inner, ["e"]]], ["f"]]


@check("located-no-extra-level")
def flat_with_locations():
    pair = pp.Word(pp.alphas)("word") + pp.Word(pp.nums)("number")
    found = pp.Located(pair).parse_string("ab 12")
    return (
        found.as_list() == [0, ["ab", "12"], 5]
        and found[1].as_dict() == {"word": "ab", "number": "12"}
        and "word" not in found
    )


@check("line-numbers-indent")
def text_or_number_of_spaces():
    def show(**options):
        return pp.testing.with_line_numbers("ab\ncd", **options).splitlines()

    plain = show()
    return (
        len(plain) > 2
        and show(indent="> ") == ["> " + line for line in plain]
        and show(indent=3) == ["   " + line for line in plain]
    )
