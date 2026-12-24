"""A replaced name is looked for in the whole guide, without a model."""

from app.services.guides.examples import CLAIM
from app.services.guides.old_names import replaced, still_using, used
from tests.test_guides_releases import CHANGED, db, module, play  # noqa: F401

LINE = "The `allow_redirects` flag is now `follow_redirects` and defaults to `False`."
CHANGE = f"## Changed\n\n* {LINE}\n* Redirects are not followed by default.\n"
CODE = '''import httpx

def old_behaviour():
    # follow_redirects comes later
    try:
        httpx.get("http://x", allow_redirects=True)
        return True
    except TypeError:
        return False

def new_behaviour():
    """allow_redirects is gone."""
    try:
        httpx.get("http://x", follow_redirects=True)
        return True
    except TypeError:
        return False
'''
JS = """async function old_behaviour() {
  return (await get(url, { allow_redirects: true })) === 1; // no follow_redirects yet
}
async function new_behaviour() {
  return (await get(url, { follow_redirects: true })) === 1;
}
"""


def say(text, content=None):
    return {"content": content or text, "cited": text}


SAYS = say("Use `allow_redirects=False` to stay.")
NAMES = {"allow_redirects": ("follow_redirects", LINE)}


def test_a_replaced_name_is_read_from_the_test_and_the_change():
    assert replaced(SAYS, CODE, CHANGE) == NAMES
    assert replaced(SAYS, JS, CHANGE) == NAMES


def test_what_does_not_prove_a_replacement():
    assert replaced(say("Redirects are followed."), CODE, CHANGE) == {}
    assert replaced(SAYS, CODE, "`allow_redirects` was removed.") == {}
    apart = "`allow_redirects` was removed.\n`follow_redirects` was added."
    assert replaced(SAYS, CODE, apart) == {}
    # The same names in both ways, only another result.
    same = CODE.replace("allow_redirects=True", "follow_redirects=True")
    assert replaced(SAYS, same, CHANGE) == {}
    assert replaced(SAYS, "code", CHANGE) == {}
    assert replaced(SAYS, "def old_behaviour():\n    return True\n", CHANGE) == {}


def test_only_names_that_mean_code_count():
    names = {"proxies": ("proxy", "`proxies` is now `proxy`")}
    assert still_using(say("Pass `proxies` to the client."), names) == "proxies"
    assert still_using(say("Company proxies are common."), names) is None
    code = "client = httpx.Client(proxies=None)"
    assert still_using(say(code, CLAIM + code), names) == "proxies"
    assert still_using(say("`proxies` was renamed to `proxy_`, `proxy`"), names) is None
    assert still_using(say("Set allow_redirects_all to true."), NAMES) is None
    assert "--no-cov" in used(say("Run it with `--no-cov`."))


def result(name, verdict, text):
    return {
        "statement_id": name,
        "verdict": verdict,
        "quote": None,
        "statements": {"content": f"Claim {name}.", "cited": text, "page": None},
    }


def guide(db, *more):  # noqa: F811
    module.check_store.get_check.return_value = {"change_text": CHANGE}
    module.check_store.list_results.return_value = [
        result("a", "wrong", "Use `allow_redirects=False` to stay."),
        result("b", "true", "Timeouts are five seconds."),
        result("c", "true", "Read cookies with `allow_redirects=False`."),
        *more,
    ]
    return module.check_store.update_result


def test_another_statement_with_the_old_name_is_questioned_and_tested(db, monkeypatch):  # noqa: F811
    update = guide(db)
    answer = {"tests": {"a": CHANGED, "c": CHANGED}}
    written, jobs = play(monkeypatch, answer, {"Claim a.": CODE})

    update.assert_called_once()
    assert update.call_args.args[2] == "c"
    fields = update.call_args.kwargs
    assert fields["verdict"] == "unsure" and fields["quote"] == LINE
    assert "`follow_redirects`" in fields["reason"] and "0.20.0" in fields["reason"]
    assert written == ["Claim a.", "Claim c."]
    assert [set(j["tests"]) for j in jobs] == [{"a"}, {"c"}]
    assert db.tests["c"]["outcome"] == "changed"


def test_an_unclear_test_of_an_old_name_is_saved_too(db, monkeypatch):  # noqa: F811
    guide(db)
    play(monkeypatch, {"tests": {"a": CHANGED}}, {"Claim a.": CODE})
    assert db.tests["c"]["outcome"] == "inconclusive"

    db.tests.clear()
    play(monkeypatch, {"tests": {"a": CHANGED}}, {"Claim a.": CODE, "Claim c.": None})
    assert db.tests["c"] == {"code": None, "outcome": "untestable"}


def test_without_a_confirmed_test_nothing_is_questioned(db, monkeypatch):  # noqa: F811
    update = guide(db)
    play(monkeypatch, {"tests": {"a": {"outcome": "still_true"}}}, {"Claim a.": CODE})
    update.assert_not_called()


def test_the_limit_of_tests_also_holds_here(db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(module.settings, "MAX_RELEASE_TESTS_PER_RUN", 2)
    update = guide(db, result("d", "true", "Or `allow_redirects=True`."))
    play(monkeypatch, {"tests": {"a": CHANGED, "c": CHANGED}}, {"Claim a.": CODE})
    assert update.call_count == 2  # both are shown, one is tested
    assert set(db.tests) == {"a", "c"}


def test_a_stopped_run_still_looks_for_old_names(db, monkeypatch):  # noqa: F811
    update = guide(db)
    db.tests["a"] = {"code": CODE, **CHANGED}
    play(monkeypatch, {"tests": {"c": CHANGED}})
    update.assert_called_once()
    assert db.tests["c"]["outcome"] == "changed"
