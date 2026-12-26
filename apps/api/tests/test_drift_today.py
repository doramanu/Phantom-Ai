from evals.drift import today
from evals.drift.today import newest, outcome, places, report, still_wrong


def test_packages_lose_only_their_fixed_versions():
    assert newest(["httpx==0.20.0", "a[b]>=1", "c==1; python_version<'3.13'"]) == [
        "httpx",
        "a[b]",
        "c; python_version<'3.13'",
    ]


def test_only_proof_of_the_new_behaviour_counts_as_wrong():
    assert outcome({"holds": True, "instead": True}) == "true again"
    assert outcome({"holds": False, "instead": True}) == "wrong"
    assert outcome({"holds": None, "instead": None}) == "unclear"


def test_a_sentence_is_found_over_line_ends_but_not_in_other_words():
    files = {"docs/a.md": "Retried 3 times by default.", "docs/b.md": "Retried often."}
    assert places("Retried 3\n  times by", files) == ["docs/a.md"]
    assert places("retried three times", files) == []


def test_pages_about_old_versions_and_tests_are_not_searched():
    for page in ("CHANGELOG.md", "docs/whatsnew/2.0.rst", "tests/data.md"):
        assert today.OLD_PAGES.search(page)
    for page in ("docs/guide.md", "src/latest.py", "docs/testing.md"):
        assert not today.OLD_PAGES.search(page)


def test_only_what_was_read_and_is_proven_is_counted():
    row = {"group": "second", "repo": "a/b", "since": "2024-01-01", "files": ["x.md"]}
    result = {
        "looked_on": "2026-01-01",
        "statements": {"pilot": 1, "practice": 1, "exam": 1, "second": 4},
        "standing": [
            row | {"case": "c", "fact": "f1", "newest": "wrong"},
            row | {"case": "c", "fact": "f2", "newest": "true again"},
            row | {"case": "c", "fact": "f3", "newest": "wrong"},
        ],
        "left_out": {"c/f3": "It describes the old version on purpose"},
    }
    assert [s["fact"] for s in still_wrong(result, ("second",))] == ["f1"]
    assert "second study: 1 of 4 (25%), in 1 projects" in report(result)
    assert "first study: 0 of 3" in report(result) and "2.0 years" in report(result)


def test_the_saved_result_fits_the_statements_of_today():
    result = today.load()
    known = {(s["group"], s["case"], s["fact"]) for s in today.wrong_statements()}
    assert {(s["group"], s["case"], s["fact"]) for s in result["standing"]} <= known
    assert sum(result["statements"].values()) == len(known)
    standing = {f"{s['case']}/{s['fact']}" for s in result["standing"]}
    assert set(result["left_out"]) <= standing
