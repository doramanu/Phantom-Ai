"""A case is one real change plus statements that were true before it.

`stale` is the human answer: true, false, or null while nobody has decided."""

import json
from dataclasses import dataclass
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "datasets" / "drift"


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


def load_cases(directory: Path = DATA_DIR) -> list[Case]:
    return [
        parse_case(json.loads(p.read_text(encoding="utf-8")))
        for p in sorted(directory.glob("*.json"))
    ]
