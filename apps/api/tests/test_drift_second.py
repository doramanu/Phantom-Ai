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
