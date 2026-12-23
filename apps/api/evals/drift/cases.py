"""A case is one real change plus statements that were true before it.

`stale` comes from running the software (see oracle): true, false, or null when
the statement is left out."""

import json
from dataclasses import dataclass
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "datasets" / "drift"
# The full study (docs/STUDY_PLAN.md) keeps its own groups apart from the pilot.
GROUPS = {
    "pilot": DATA_DIR,
    "practice": DATA_DIR / "practice",
    "exam": DATA_DIR / "exam",
}


class CaseError(ValueError):
    pass


@dataclass(frozen=True)
class Change:
    path: str
    before: str  # empty when the text is new
    after: str  # empty when the text was removed


@dataclass(frozen=True)
class Fact:
    id: str
    text: str
    path: str  # the file the statement came from
    cited: str  # the exact passage it relied on
    stale: bool | None


@dataclass(frozen=True)
class Case:
    id: str
    source: str  # link to the real change
    license: str
    changes: list[Change]
    facts: list[Fact]


def parse_case(data: dict) -> Case:
    try:
        changes = [Change(**c) for c in data["changes"]]
        facts = [Fact(**f) for f in data["facts"]]
        case = Case(data["id"], data["source"], data["license"], changes, facts)
    except (KeyError, TypeError) as exc:
        raise CaseError(f"Missing or unknown field: {exc}") from None
    if not case.changes or not case.facts:
        raise CaseError(f"{case.id}: needs at least one change and one fact")
    if len({f.id for f in case.facts}) != len(case.facts):
        raise CaseError(f"{case.id}: fact ids must be unique")
    for fact in case.facts:
        if fact.stale is not None and not isinstance(fact.stale, bool):
            raise CaseError(f"{case.id}/{fact.id}: stale must be true, false or null")
    return case


def set_label(directory: Path, case_id: str, fact_id: str, stale: bool | None) -> bool:
    """Writes one answer into its case file. False if there is no such fact."""
    for path in directory.rglob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["id"] != case_id:
            continue
        for fact in data["facts"]:
            if fact["id"] == fact_id:
                fact["stale"] = stale
                text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
                path.write_text(text, encoding="utf-8", newline="\n")
                return True
    return False


def load_cases(directory: Path = DATA_DIR) -> list[Case]:
    return [
        parse_case(json.loads(p.read_text(encoding="utf-8")))
        for p in sorted(directory.glob("*.json"))
    ]
