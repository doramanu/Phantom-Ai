import contextlib
import io
import re
import subprocess
import sys

import pyparsing as pp
from harness import check, clean_env, instead

TEXT = "   A\n      100"


def printed(run):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        run()
    return out.getvalue()


def debug_positions():
    """Line and column of every match that set_debug() reports."""
    word = pp.Word(pp.alphanums).set_name("word").set_debug()
    text = printed(lambda: word[...].parse_string(TEXT))
    matched = re.findall(r"at loc \d+\((\d+),(\d+)\)(?:\n.*){2}\nMatched word", text)
    return [(int(line), int(column)) for line, column in matched]


def shown_positions():
    """Line and column at which with_line_numbers shows the two words."""
    lines = pp.testing.with_line_numbers(TEXT).splitlines()
    ruler = next(line for line in lines if line.strip().startswith("1234567890"))
    first = ruler.index("1")
    found = []
    for line in lines[lines.index(ruler) + 1 :]:
        number, text = line.split(":", 1)
        at = len(number) + 1 + len(text) - len(text.lstrip())
        found.append((int(number), at - first + 1))
    return found


@check("line-numbers-match-debug")
def same_positions():
    return debug_positions() == shown_positions() == [(1, 4), (2, 7)]


@instead("line-numbers-match-debug")
def last_line_only_as_line_one():
    return debug_positions() == [(1, 4), (2, 7)] and shown_positions() == [(1, 7)]


@check("set-break-debugger")
def stops_in_pdb():
    code = """
import pyparsing as pp

word = pp.Word(pp.alphas)
stop = pp.Word(pp.nums).set_break()
print("before")
print((word + stop).parse_string("abc 12"))
"""

    def run(source):
        return subprocess.run(
            [sys.executable, "-c", source],
            env=clean_env(),
            input="p 'in the ' + 'debugger'\ncontinue\n",
            capture_output=True,
            text=True,
            timeout=60,
        )

    stopped, free = run(code), run(code.replace(".set_break()", ""))
    return (
        stopped.returncode == free.returncode == 0
        and "(Pdb)" in stopped.stdout
        and "in the debugger" in stopped.stdout
        and "['abc', '12']" in stopped.stdout
        and "(Pdb)" not in free.stdout
    )


@check("transform-string-replaces")
def only_matches_change():
    number = pp.Word(pp.nums).set_parse_action(lambda t: str(int(t[0]) * 2))
    return number.transform_string("a 1,  b\t21\n c") == "a 2,  b\t42\n c"


@check("run-tests-output")
def results_and_marked_failure():
    number = pp.Word(pp.nums).set_name("number")("value")
    text = printed(lambda: number.run_tests(["123", "12x"]))
    good, _, bad = text.partition("12x")
    marker = next(line for line in bad.splitlines() if line.strip() == "^")
    return (
        "123" in good
        and "['123']" in good
        and marker == "  ^"
        and "FAIL: Expected end of text" in bad
    )


@check("quoted-string-escapes")
def real_tab_and_newline():
    def read(**options):
        quoted = pp.QuotedString('"', esc_char="\\", **options)
        return quoted.parse_string(r'"a\tb\nc"')[0]

    return read() == "a\tb\nc" and "\t" not in read(convert_whitespace_escapes=False)


@check("regex-named-groups")
def groups_become_names():
    date = pp.Regex(r"(?P<year>\d{4})-(?P<month>\d\d)")
    found = date.parse_string("2024-10")
    return found.as_dict() == {"year": "2024", "month": "10"} and found.year == "2024"


@check("set-name-in-messages")
def name_is_shown():
    def message(expr):
        try:
            expr.parse_string("x")
        except pp.ParseException as exc:
            return str(exc)

    named = pp.Word(pp.nums).set_name("house number").set_debug()
    text = []
    trace = printed(lambda: text.append(message(named)))
    return (
        text[0].startswith("Expected house number")
        and "Match house number at loc 0" in trace
        and "house number" not in message(pp.Word(pp.nums))
    )


@check("condition-raises")
def false_stops_the_parser():
    year = pp.Word(pp.nums).add_condition(lambda t: int(t[0]) >= 2000)
    try:
        year.parse_string("1999")
    except pp.ParseException:
        return year.parse_string("2024").as_list() == ["2024"]
    return False
