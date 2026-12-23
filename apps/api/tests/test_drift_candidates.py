import json

from evals.drift.candidates import (
    OUT,
    PRACTICE_PROJECTS,
    arrange,
    feature_releases,
    note_of,
)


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
