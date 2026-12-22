import json

import pytest

from evals.drift.__main__ import (
    fill_judgements,
    label,
    load_judgements,
    recorded_judge,
    run,
)
from evals.drift.cases import CaseError, load_cases, parse_case
from evals.drift.methods import cited_text_changed, parse_judgement
from evals.drift.metrics import score


def fact(fact_id, text, cited, stale, path="docs/retry.md"):
    return {
        "id": fact_id,
        "text": text,
        "path": path,
        "cited": cited,
        "stale": stale,
    }


CASE = {
    "id": "demo",
    "source": "https://example.test/change",
    "license": "made up for tests",
    "changes": [
        {
            "path": "docs/limits.md",
            "before": "Uploads may be 10 MB.",
            "after": "Uploads may be 5 MB.",
        },
        {
            "path": "docs/payments.md",
            "before": "",
            "after": "Payment requests are never retried.",
        },
    ],
    "facts": [
        fact(
            "size",
            "Uploads may be 10 MB.",
            "Uploads may be 10 MB.",
            True,
            "docs/limits.md",
        ),
        fact(
            "retry",
            "Failed requests are retried 3 times.",
            "Requests are retried 3 times.",
            True,
        ),
        fact("colour", "The button is blue.", "A blue button.", False),
    ],
}


def demo():
    return parse_case(CASE)


def test_the_real_cases_load_with_credit_and_unique_names():
    cases = load_cases()
    assert len(cases) == 12
    assert len({c.id for c in cases}) == 12
    assert sum(len(c.facts) for c in cases) == 93
    assert all(c.source.startswith("https://github.com/") for c in cases)
    assert all("Copyright" in c.license for c in cases)


async def says_payments_break_retries(item, changes):
    return "stale" if item.id in ("size", "retry") else "valid"


def test_watching_cited_text_sees_only_its_own_source():
    case = demo()
    assert [cited_text_changed(f, case.changes) for f in case.facts] == [
        True,
        False,
        False,
    ]


async def test_cited_method_misses_the_hidden_case():
    report = await run([demo()], "cited", None)
    assert (report["recall"], report["precision"]) == (0.5, 1.0)
    assert report["hidden_recall"] == 0.0
    assert report["model_calls"] == 0


async def test_search_from_the_change_finds_it_with_fewer_calls_than_rescan():
    searched = await run([demo()], "search", says_payments_break_retries)
    rescanned = await run([demo()], "rescan", says_payments_break_retries)

    assert searched["hidden_recall"] == rescanned["hidden_recall"] == 1.0
    assert searched["model_calls"] < rescanned["model_calls"]


def test_unlabelled_and_unsure_are_not_counted_as_answers():
    case = parse_case(
        {
            **CASE,
            "facts": [
                fact("a", "A.", "A.", None),
                fact("b", "B.", "B.", True),
            ],
        }
    )
    report = score([case], {"demo": {"a": "stale", "b": "unsure"}})

    assert report["labelled"] == 1
    assert (report["recall"], report["precision"], report["unsure"]) == (0.0, None, 1)


@pytest.mark.parametrize("raw", ["", "no json", '{"verdict": "maybe"}'])
def test_an_unreadable_judgement_is_unsure(raw):
    assert parse_judgement(raw) == "unsure"


def test_bad_cases_are_rejected():
    with pytest.raises(CaseError):
        parse_case({**CASE, "facts": [fact("a", "A.", "A.", "yes")]})
    with pytest.raises(CaseError):
        parse_case({**CASE, "facts": []})


def test_labelling_saves_answers_and_leaves_skipped_ones(tmp_path):
    case = {**CASE, "facts": [fact("a", "A.", "A.", None), fact("b", "B.", "B.", None)]}
    path = tmp_path / "demo.json"
    path.write_text(json.dumps(case), encoding="utf-8")
    replies = iter(["maybe", "n", "s"])

    assert label(tmp_path, ask=lambda _: next(replies)) == 1
    assert [f.stale for f in load_cases(tmp_path)[0].facts] == [True, None]


def test_labelling_one_case_shows_its_change_once_and_again_on_request(
    tmp_path, capsys
):
    facts = [fact("a", "A.", "A.", None), fact("b", "B.", "B.", None)]
    for name in ("first", "second"):
        data = {**CASE, "id": name, "facts": facts}
        (tmp_path / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    replies = iter(["y", "r", "n"])

    assert label(tmp_path, ask=lambda _: next(replies), only="second") == 2
    out = capsys.readouterr().out
    assert out.count("Payment requests are never retried.") == 2
    assert "first" not in out
    assert [f.stale for c in load_cases(tmp_path) for f in c.facts][:2] == [None, None]


def test_every_committed_case_loads_and_cites_real_text():
    for case in load_cases():
        for item in case.facts:
            assert item.cited.strip(), f"{case.id}/{item.id}"


async def test_replies_are_saved_and_never_asked_twice(tmp_path):
    path, asked = tmp_path / "replies.json", []

    async def complete(prompt):
        asked.append(prompt)
        if len(asked) == 2:
            raise RuntimeError("rate limit")
        return '{"verdict": "stale"}', "some-model"

    cases = [demo()]
    assert await fill_judgements(cases, complete, path, at_once=1) == 2
    assert await fill_judgements(cases, complete, path, at_once=1) == 0
    assert len(asked) == 4  # one reply kept, one failure, two asked later

    judge = recorded_judge(load_judgements(path))
    report = await run(cases, "rescan", judge)
    assert (report["recall"], report["precision"]) == (1.0, 0.667)


# ---------- the product's claim checker, scored on the pilot ----------


def test_recorded_evidence_covers_every_statement_and_every_alarm_has_proof():
    from app.services.guides.compare import flat
    from evals.drift.evidence import change_text, load_recorded

    recorded = load_recorded()
    cases = load_cases()
    assert set(recorded) == {c.id for c in cases}
    for case in cases:
        facts = recorded[case.id]["facts"]
        assert set(facts) == {f.id for f in case.facts}
        for fact in facts.values():
            if fact["final"] == "wrong":
                assert fact["quote"] in flat(change_text(case))


def test_evidence_report_counts_both_lists_the_user_sees():
    from evals.drift.evidence import load_recorded, report

    results = report(load_cases(), load_recorded())
    assert results["shown"]["recall"] >= results["now wrong"]["recall"]
    assert results["now wrong"]["precision"] >= results["first look"]["precision"]


def test_recorded_release_tests_match_their_results():
    from evals.drift.release_tests import JOBS, RESULTS, report

    jobs = {j["id"]: j for j in json.loads(JOBS.read_text(encoding="utf-8"))}
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    assert {r["id"]: set(r["tests"]) for r in results} == {
        i: set(j["tests"]) for i, j in jobs.items()
    }
    counts = report()
    assert counts["alarms"] == sum(
        counts[k] for k in ("confirmed", "cleared", "no clear answer")
    )
