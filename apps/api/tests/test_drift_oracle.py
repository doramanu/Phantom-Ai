import json
import re

import pytest

from evals.drift.__main__ import load_judgements, recorded_judge, run
from evals.drift.cases import GROUPS, load_cases
from evals.drift.oracle.__main__ import RESULTS, check_file, differences, verdict
from evals.drift.second import CASES as SECOND


def seen(holds=None, instead=None, error=None):
    return {
        "holds": holds,
        "instead": instead,
        "error": error,
        "instead_error": None,
    }


@pytest.mark.parametrize(
    ("old", "new", "answer"),
    [
        (seen(True), seen(True), "valid"),
        (seen(True), seen(False, instead=True), "stale"),
        # Failing is not enough: the new behaviour must be shown too.
        (seen(True), seen(False), "excluded"),
        (seen(True), seen(error="NameError: typo"), "excluded"),
        # Never true to begin with, or the check itself is broken.
        (seen(False), seen(False, instead=True), "excluded"),
        ({"skipped": "advice"}, {"skipped": "advice"}, "excluded"),
    ],
)
def test_only_clear_evidence_gives_an_answer(old, new, answer):
    assert verdict(old, new)[0] == answer


FOLDERS = [*GROUPS.values(), SECOND]
ALL_CASES = [case for folder in FOLDERS for case in load_cases(folder)]


def test_every_statement_has_a_check_or_a_reason_to_leave_it_out():
    for case in ALL_CASES:
        code = check_file(case.id).read_text(encoding="utf-8")
        found = re.findall(r'\b(?:check|skip)\(\s*"([a-z0-9-]+)"', code)
        assert sorted(found) == sorted(f.id for f in case.facts), case.id


def test_labels_are_exactly_the_recorded_answers():
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    labels = {"valid": False, "stale": True, "excluded": None}
    assert set(results) == {case.id for case in ALL_CASES}
    for case in ALL_CASES:
        answers = results[case.id]["facts"]
        assert {f.id: f.stale for f in case.facts} == {
            k: labels[v["verdict"]] for k, v in answers.items()
        }, case.id


def test_a_changed_answer_is_reported():
    def result(answer):
        return {"demo": {"facts": {"a": {"verdict": answer}}}}

    assert differences(result("valid"), result("valid")) == []
    assert len(differences(result("valid"), result("stale"))) == 1
    assert differences({}, result("stale")) == []


async def test_published_pilot_results_match_the_recorded_data():
    judge = recorded_judge(load_judgements())
    found = {}
    for method in ("rescan", "cited", "search"):
        report = await run(load_cases(), method, judge)
        found[method] = (report["recall"], report["precision"], report["hidden_recall"])
    # The numbers in docs/PILOT_RESULTS.md.
    assert found == {
        "rescan": (0.897, 0.565, 0.667),
        "cited": (0.69, 0.556, 0.0),
        "search": (0.759, 0.564, 0.222),
    }
