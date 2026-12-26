import json

import pytest

from evals.drift import second_study, study


def test_nothing_is_shown_before_every_method_is_finished():
    with pytest.raises(study.Locked, match="Phantom"):
        second_study.finished({m: {} for m in ("A", "B", "C", "Names")})
    done = {m: {} for m in second_study.METHODS}
    assert second_study.finished(done) == done


def test_the_study_opens_only_with_the_frozen_files(tmp_path, monkeypatch):
    frozen = tmp_path / "frozen.json"
    with pytest.raises(study.Locked, match="locked until"):
        second_study.open_cases(frozen)
    monkeypatch.setattr(second_study, "fingerprint", lambda: {"a": "1"})
    frozen.write_text(json.dumps({"files": {"a": "2"}}), encoding="utf-8")
    with pytest.raises(study.Locked, match="changed"):
        second_study.open_cases(frozen)


def test_the_first_study_keeps_its_own_lock():
    ours = second_study.fingerprint()
    assert set(study.FROZEN_FILES) <= set(ours)
    assert "evals/drift/second_order.json" in ours
    assert not any("/exam/" in name for name in ours)


def test_the_lead_per_release_and_per_project():
    rows = {
        "Phantom": {"a1": (2, 2, 2, 2, 1, 1), "a2": (1, 1, 1, 1, 0, 0)},
        "B": {"a1": (2, 1, 3, 1, 1, 0), "a2": (1, 0, 0, 0, 0, 0)},
    }
    assert second_study.lead(rows).startswith("3 against 1 of 3, range +")
    summed = second_study.by_project(rows, {"a1": "a", "a2": "a"})
    assert summed["Phantom"] == {"a": (3, 3, 3, 3, 1, 1)}
    assert second_study.lead({m: {} for m in rows}) == "no wrong statement"
