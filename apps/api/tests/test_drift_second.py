import random

from evals.drift import candidates, second
from evals.drift.cases import GROUPS, load_cases


def release(day):
    return {"old": "1.0", "new": day, "day": day}


def test_a_release_the_model_cannot_know_comes_first():
    days = ["2021-05-01", "2022-05-01", "2023-05-01", "2026-06-01", "2026-07-01"]
    order = second.order_of([release(d) for d in days], random.Random(3))
    assert order[0]["day"] > second.MODEL_KNOWS_UNTIL
    assert sorted(r["day"] for r in order) == days
    assert len(second.order_of([release(d) for d in days[:3]], random.Random(3))) == 3


def test_the_order_is_repeatable_and_leaves_out_empty_projects():
    found = {n: {"usable": [release("2022-01-01")]} for n in "abcdef"}
    found["empty"] = {"usable": []}
    assert list(second.arrange(found)) == list(second.arrange(found))
    assert "empty" not in second.arrange(found)


def test_no_project_was_used_before():
    used = {c.source.split("/")[4] for g in GROUPS.values() for c in load_cases(g)}
    assert not used & {repo.split("/")[1] for repo, _ in second.PROJECTS.values()}
    assert not set(second.NEW_PROJECTS) & set(candidates.PROJECTS)
    assert len(second.PROJECTS) == 45


def test_cases_are_taken_in_rounds_until_enough_are_wrong(monkeypatch):
    monkeypatch.setattr(second, "ENOUGH", 3)
    order = {n: {"usable": [{"new": v} for v in "abc"]} for n in ("one", "two")}

    def case(project, new, wrong):
        facts = [{"stale": None}, {"stale": False}, {"stale": wrong}]
        return {"id": project + new, "project": project, "new": new, "facts": facts}

    built = [
        case("one", "c", True),  # the third release, but the second suitable one
        case("one", "a", True),
        case("two", "a", False),
        case("two", "b", True),
        case("two", "c", True),
    ]
    assert second.members(built, order) == ["onea", "twoa", "onec", "twob"]
    monkeypatch.setattr(second, "AT_MOST", 2)
    assert second.members(built, order) == ["onea", "twoa"]
