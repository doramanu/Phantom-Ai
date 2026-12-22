"""Scores verdicts against the recorded answers. Facts left out are skipped and
"unsure" never counts as a flag.

A "hidden" case is computed, not labelled: the fact became stale although the
passage it cited did not change."""

from evals.drift.cases import Case
from evals.drift.methods import cited_text_changed


def _ratio(top: int, bottom: int) -> float | None:
    return round(top / bottom, 3) if bottom else None


def score(cases: list[Case], verdicts: dict[str, dict[str, str]]) -> dict:
    rows = [
        (case, fact, verdicts[case.id][fact.id])
        for case in cases
        for fact in case.facts
        if fact.stale is not None
    ]
    flagged = [f for _, f, v in rows if v == "stale"]
    stale = [(c, f, v) for c, f, v in rows if f.stale]
    hidden = [v for c, f, v in stale if not cited_text_changed(f, c.changes)]
    return {
        "labelled": len(rows),
        "stale": len(stale),
        "recall": _ratio(sum(v == "stale" for *_, v in stale), len(stale)),
        "precision": _ratio(sum(f.stale for f in flagged), len(flagged)),
        "hidden_stale": len(hidden),
        "hidden_recall": _ratio(hidden.count("stale"), len(hidden)),
        "unsure": sum(v == "unsure" for *_, v in rows),
    }
