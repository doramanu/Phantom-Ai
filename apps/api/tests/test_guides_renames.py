import pytest

from app.services.guides.examples import CLAIM
from app.services.guides.renames import doubt_about, find_renames, still_uses


def pairs(note: str) -> list[tuple[str, str]]:
    return [(r.old, r.new) for r in find_renames(note)]


def claim(cited: str, content: str | None = None) -> dict:
    return {"content": content or cited, "cited": cited}


@pytest.mark.parametrize(
    ("note", "found"),
    [
        ("- `chalk.stderr` → `chalkStderr`", [("chalk.stderr", "chalkStderr")]),
        (
            "Renamed the `signal` option to `cancelSignal`. (#880)",
            [("signal", "cancelSignal")],
        ),
        (
            "The `allow_redirects` flag is now `follow_redirects` now.",
            [("allow_redirects", "follow_redirects")],
        ),
        (
            "`execPath` has been renamed to [`nodePath`](docs/api.md#x).",
            [("execPath", "nodePath")],
        ),
        (
            "`getOutColumns()` -> `getOutHelpWidth()`",
            [("getOutColumns", "getOutHelpWidth")],
        ),
        (
            "``download_name`` replaces ``attachment_filename``.",
            [("attachment_filename", "download_name")],
        ),
        (
            "Removed the `.enabled` property in favor of `.level`.",
            [(".enabled", ".level")],
        ),
        (
            "`Defaults` was replaced by :class:`~pkg.Options`.",
            [("Defaults", "pkg.Options")],
        ),
    ],
)
def test_reads_how_notes_write_a_rename(note, found):
    assert pairs(note) == found


@pytest.mark.parametrize(
    "note",
    [
        "Use `utf-8` as the default instead of `charset_normalizer`.",
        "`timeout` is now `None` by default.",
        "`session.name` is now `rootdir` in reports.",  # no word in common
        "Bumped `follow-redirects` (`1.15.11` → `1.16.0`).",
        "`run(a, b)` -> `run(a)`",
        "Renamed `id` to `key`.",  # too short to look for
    ],
)
def test_leaves_other_sentences_alone(note):
    assert pairs(note) == []


def test_the_proof_is_the_words_of_the_note():
    note = "Changes:\n\n- Renamed `execPath` to [`nodePath`](docs/api.md#x).\n- Faster."
    [rename] = find_renames(note)
    assert rename.line == "Renamed `execPath` to [`nodePath`](docs/api.md#x)."
    assert rename.line in note
    assert doubt_about(rename)["verdict"] == "unsure"


def test_a_long_line_is_cut_around_the_name():
    note = "word " * 200 + "`old_name` → `new_name`"
    [rename] = find_renames(note)
    assert "`old_name` → `new_name`" in rename.line and len(rename.line) <= 300


RENAMES = find_renames(
    "- `allow_redirects` → `follow_redirects`\n"
    "- `chalk.stderr` → `chalkStderr`\n"
    "- `chalk.stderr.supportsColor` → `supportsColorStderr`\n"
    "- Renamed the `signal` option to `cancelSignal`."
)


@pytest.mark.parametrize(
    ("statement", "old"),
    [
        (claim("pass ``allow_redirects=False``"), "allow_redirects"),
        (claim("client.allow_redirects is kept"), "allow_redirects"),
        (
            claim("`chalk.stderr.supportsColor` is exposed."),
            "chalk.stderr.supportsColor",
        ),
        (claim("Set the `signal` option to stop it."), "signal"),
        (claim("run(cmd, { signal: stop })", f"{CLAIM}"), "signal"),
    ],
)
def test_finds_the_old_name(statement, old):
    assert still_uses(statement, RENAMES).old == old


@pytest.mark.parametrize(
    "statement",
    [
        claim("Send a signal to the process."),  # only a word
        claim("process.signal(9)", f"{CLAIM}"),  # something else
        claim("my_allow_redirects_setting"),
        claim("`allow_redirects` is now called `follow_redirects`."),  # knows it
    ],
)
def test_leaves_other_statements_alone(statement):
    assert still_uses(statement, RENAMES) is None


def test_only_the_name_of_that_owner():
    renames = find_renames("Rename `make_fn` `omit_default` to `skip_default`.")
    assert [(r.old, r.owner) for r in renames] == [("omit_default", "make_fn")]
    assert still_uses(claim("`other(omit_default=1)`"), renames) is None
    assert still_uses(claim("`make_fn(omit_default=1)`"), renames)
