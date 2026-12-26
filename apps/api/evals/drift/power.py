"""How big must a second study be? (docs/SECOND_STUDY_PLAN.md)

    uv run python -m evals.drift.power

Plays many imaginary studies, built by drawing from the exam's releases that had a
wrong statement, and counts how often one would prove that Phantom finds more than
watching the cited text. Uses saved answers only."""

import asyncio
import random
from concurrent.futures import ProcessPoolExecutor

from evals.drift import study

SIZES = (10, 20, 30, 40, 50)  # releases with at least one wrong statement
LEADS = {"as in the exam": 1.0, "half of it": 0.5, "none": 0.0}
STUDIES, DRAWS = 400, 400

Row = tuple[int, int, int]  # wrong, found by Phantom, found by watching


def exam_rows() -> list[Row]:
    cases = study.open_group("exam")
    found = asyncio.run(study.verdicts_of(cases, study.SAVED / "exam"))
    ours, theirs = (study.counts(cases, found[m]["verdicts"]) for m in ("Phantom", "B"))
    return [(ours[i][0], ours[i][1], theirs[i][1]) for i in ours if ours[i][0]]


def imagine(rows: list[Row], size: int, lead: float, dice: random.Random) -> list[Row]:
    """The two results of a release change places often enough to leave this lead."""
    drawn = []
    for wrong, ours, theirs in dice.choices(rows, k=size):
        if dice.random() < (1 - lead) / 2:
            ours, theirs = theirs, ours
        drawn.append((wrong, ours, theirs))
    return drawn


def proves(rows: list[Row], dice: random.Random, draws: int = DRAWS) -> bool:
    """The same rule as in the exam: the whole 95% range is above zero."""
    leads = []
    for _ in range(draws):
        again = dice.choices(rows, k=len(rows))
        leads.append(sum(o - t for _, o, t in again) / sum(w for w, _, _ in again))
    return sorted(leads)[round(0.025 * (draws - 1))] > 0


def chance(rows: list[Row], size: int, lead: float) -> float:
    dice = random.Random(f"{study.SEED} {size} {lead}")
    hits = sum(proves(imagine(rows, size, lead, dice), dice) for _ in range(STUDIES))
    return hits / STUDIES


def main() -> None:
    rows = exam_rows()
    jobs = [(size, lead) for size in SIZES for lead in LEADS.values()]
    with ProcessPoolExecutor(4) as pool:
        found = list(pool.map(chance, [rows] * len(jobs), *zip(*jobs, strict=True)))
    print("Releases with a wrong statement |", " | ".join(LEADS))
    for i, size in enumerate(SIZES):
        part = found[i * len(LEADS) : (i + 1) * len(LEADS)]
        print(size, "|", " | ".join(f"{p:.0%}" for p in part))


if __name__ == "__main__":
    main()
