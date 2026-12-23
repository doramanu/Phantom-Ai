import json

import pytest

from evals.drift.candidates import (
    OUT,
    PRACTICE_PROJECTS,
    arrange,
    feature_releases,
    note_of,
)
from evals.drift.cases import GROUPS
from evals.drift.collect import QuoteError, edit_of


def test_a_feature_release_is_compared_with_the_last_one_of_the_line_before():
    tags = [
        ("v1.0.0", "2020-05-01"),
        ("v1.1.0", "2022-01-01"),
        ("v1.1.3", "2022-03-01"),
        ("v1.2.0rc1", "2022-04-01"),
        ("v1.2.0", "2022-05-01"),
        ("v1.1.4", "2022-09-01"),  # a repair of the old line, made afterwards
        ("nightly", "2022-10-01"),
    ]
    assert feature_releases(tags) == [
        {"old": "v1.0.0", "new": "v1.1.0", "day": "2022-01-01"},
        {"old": "v1.1.3", "new": "v1.2.0", "day": "2022-05-01"},
    ]


def test_the_note_ends_at_the_next_version():
    underlined = "2.1.0\n=====\n\n- Removed x. See 2.0.0.\n\n2.0.9\n=====\n\nold"
    assert note_of(underlined, "2.1.0").endswith("See 2.0.0.")
    hashes = (
        "# Changes\n\n## [25.1.0](link) - 2025\n\n### Changed\n- a\n\n## 24.3.0\n- b"
    )
    assert note_of(hashes, "25.1.0").endswith("- a")
    assert (
        note_of("**4.0.0**\n\n- a\n\n**3.7.1**\n\n- b", "4.0.0") == "**4.0.0**\n\n- a"
    )
    assert note_of("Version 3.1.0\n-------------\n\n- a", "3.1.0").endswith("- a")
    assert note_of(underlined, "2.1.1") == ""


def test_the_order_is_random_but_repeatable():
    usable = [{"new": str(n), "day": f"2022-01-{n:02}"} for n in range(1, 20)]
    found = {f"p{n}": {"usable": usable} for n in range(12)}
    first = arrange(found, seed=1)
    assert first == arrange(found, seed=1) != arrange(found, seed=2)
    groups = [p["group"] for p in first.values()]
    assert groups.count("practice") == PRACTICE_PROJECTS
    assert [r["new"] for r in first["p0"]["usable"]] != [r["new"] for r in usable]


def test_no_study_project_was_in_the_pilot():
    recorded = json.loads(OUT.read_text(encoding="utf-8"))
    pilot = {"httpx", "flask", "click", "pytest", "pydantic", "uv"}
    assert len(recorded) == 29 and not pilot & set(recorded)


def test_study_cases_follow_the_random_order():
    """The first suitable releases are taken, and every one passed over has a reason."""
    arranged = json.loads(OUT.read_text(encoding="utf-8"))
    skipped = json.loads(OUT.with_name("skipped.json").read_text(encoding="utf-8"))
    passed_over = {(s["project"], s["release"]) for s in skipped if s["why"]}
    taken = {}
    for group in ("practice", "exam"):
        for path in GROUPS[group].glob("*.json"):
            case = json.loads(path.read_text(encoding="utf-8"))
            assert arranged[case["project"]]["group"] == group, case["id"]
            taken.setdefault(case["project"], set()).add(case["new"])
    for project, releases in taken.items():
        order = [r["new"] for r in arranged[project]["usable"]]
        last = max(order.index(r) for r in releases)
        assert {
            r for r in order[: last + 1] if (project, r) not in passed_over
        } == releases, project
        assert len(releases) <= 2


# ---------- filling in what changed ----------


OLD = "# Limits\n\nUploads may be\n10 MB.\n\nPayments are retried."


def test_an_edited_passage_is_found_with_its_new_text():
    new = "# Limits\n\nUploads may be 5 MB.\n\nPayments are retried."
    assert edit_of(OLD, new, "Uploads may be 10 MB.") == (
        "Uploads may be\n10 MB.",
        "Uploads may be 5 MB.",
    )
    assert edit_of(OLD, new, "Payments are retried.") is None


def test_a_removed_passage_has_no_new_text():
    assert edit_of(OLD, "# Limits", "Payments are retried.") == (
        "Payments are retried.",
        "",
    )


def test_a_quote_that_is_not_in_the_old_guide_is_refused():
    with pytest.raises(QuoteError):
        edit_of(OLD, OLD, "Uploads may be 20 MB.")
