from evals.drift import paragraphs
from evals.drift.cases import GROUPS, load_cases


def test_the_old_guide_can_be_found_for_every_case_of_the_study():
    for group in ("practice", "exam"):
        for case in load_cases(GROUPS[group]):
            url = paragraphs.guide_url(case, "docs/a.md")
            assert url.startswith("https://raw.githubusercontent.com/")
            assert url.endswith("/docs/a.md") and "..." not in url


def test_every_recorded_text_was_read():
    for rows in paragraphs.load().values():
        result = paragraphs.report(rows)
        assert result["not read yet"] == 0
        assert result["good"] <= result["written"] <= result["wrong statements"]
