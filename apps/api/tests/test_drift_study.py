import json

import pytest

from evals.drift import names, study
from evals.drift.cases import GROUPS, load_cases, parse_case
from evals.drift.package_names import names_in


def demo(case_id="demo", stale=True):
    return parse_case(
        {
            "id": case_id,
            "source": "https://example.test",
            "license": "made up",
            "changes": [{"path": "a.md", "before": "Old text.", "after": "New text."}],
            "facts": [
                {
                    "id": "named",
                    "text": "`load(path, strict=True)` reads a file.",
                    "path": "a.md",
                    "cited": "Old text.",
                    "stale": stale,
                },
                {
                    "id": "hidden",
                    "text": "Files are read twice, never by strict.",
                    "path": "b.md",
                    "cited": "Twice.",
                    "stale": stale,
                },
            ],
        }
    )


def test_names_come_from_code_not_from_talk_about_it():
    found = names_in(
        'class Reader:\n    """Was called OldReader."""\n'
        "    def load(self, path):\n        # old_load is gone\n"
        '        return self.kept.get("max_age", "two words", mode=1)\n'
    )
    assert {"Reader", "load", "path", "kept", "max_age", "mode"} <= found
    assert not found & {"OldReader", "old_load", "two words"}


def test_an_alarm_needs_a_code_name_that_was_there_before_and_is_gone():
    case = demo()
    gone = names.gone(case, old={"load", "strict", "other"}, new={"load"})
    assert gone == ["strict"]  # "path" was never there, "other" is not mentioned
    # The word "strict" outside code marks does not count.
    assert names.alarms(case, gone) == {"named": "stale", "hidden": "valid"}


def test_the_exam_stays_locked_until_frozen_and_while_nothing_changed(tmp_path):
    frozen = tmp_path / "frozen.json"
    with pytest.raises(study.Locked, match="locked until"):
        study.open_group("exam", frozen)

    files = study.fingerprint()
    assert sum("/exam/" in name for name in files) == 24
    frozen.write_text(json.dumps({"files": files}), encoding="utf-8")
    assert len(study.open_group("exam", frozen)) == 24

    files["app/services/guides/judge.py"] = "another version"
    frozen.write_text(json.dumps({"files": files}), encoding="utf-8")
    with pytest.raises(study.Locked, match="code changed"):
        study.open_group("exam", frozen)


def test_no_method_has_answers_for_the_exam_before_it_is_frozen():
    if study.FROZEN.exists():
        pytest.skip("frozen: the exam may run")
    exam = {c.id for c in load_cases(GROUPS["exam"])}
    assert not exam & set(names.load_recorded())
    assert not (study.SAVED / "exam").exists()


def test_freezing_twice_is_refused(tmp_path):
    path = tmp_path / "frozen.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit, match="Already frozen"):
        study.freeze(path)


def test_new_questions_make_old_answers_invalid(monkeypatch):
    before = study.phantom_version(demo())
    monkeypatch.setattr(study.checker, "DOUBT_PROMPT", "another question")
    assert study.phantom_version(demo()) != before


async def test_methods_without_all_answers_are_not_reported(tmp_path):
    cases = load_cases(GROUPS["practice"])
    assert set(await study.verdicts_of(cases, tmp_path)) == {"B", "Names"}


def test_counts_and_ranges_are_per_release():
    cases = [demo(str(n), stale=n < 5) for n in range(10)]
    half = {c.id: {"named": "stale", "hidden": "valid"} for c in cases}
    everything = {c.id: {"named": "stale", "hidden": "stale"} for c in cases}
    per_case = {
        "B": study.counts(cases, half),
        "Phantom": study.counts(cases, everything),
    }
    assert per_case["B"]["0"] == (2, 1, 1, 1, 1, 0)
    assert per_case["B"]["9"] == (0, 0, 1, 0, 0, 0)

    spread = study.ranges(per_case, draws=300)
    assert spread["B", "found"] == (0.5, 0.5)
    assert spread["Phantom minus B", "found"] == (0.5, 0.5)
    low, high = spread["Phantom", "right"]
    assert low < 0.5 < high
    assert spread == study.ranges(per_case, draws=300)  # the same every time
