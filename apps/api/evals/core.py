"""Eval harness core: text scorers, result types and report aggregation.

Everything here is pure (no network), so it is unit-tested in CI. The suites
that call real models live in suites.py."""

import math
import re
from dataclasses import asdict, dataclass, field

# Phrases a grounded answer uses when the documents do not contain the answer.
REFUSAL = re.compile(
    r"(couldn'?t find|could not find|can'?t find|cannot find|not found|"
    r"(?:does|do|did) not (?:contain|mention|include|specify|say|provide|have|cover)|"
    r"(?:doesn'?t|don'?t|didn'?t) (?:contain|mention|include|specify|say|provide|have|cover)|"
    r"no (?:relevant |specific )?(?:information|mention|details|data)|"
    r"isn'?t (?:in|mentioned|covered|included|specified)|"
    r"(?:is|are) not (?:in|mentioned|covered|included|specified|available))",
    re.IGNORECASE,
)
_CITATION = re.compile(r"\[(\d+)\]")


def normalize(text: str) -> str:
    """Lower-case, straighten quotes, drop thousands separators, collapse spaces."""
    text = text.lower().replace("\u2019", "'").replace("\u2018", "'")
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    return " ".join(text.split())


def has_all_groups(text: str, groups: list[list[str]]) -> bool:
    """Every group must be satisfied by at least one of its alternatives."""
    body = normalize(text)
    return all(any(normalize(alt) in body for alt in group) for group in groups)


def has_none(text: str, forbidden: list[str]) -> bool:
    body = normalize(text)
    return not any(normalize(item) in body for item in forbidden)


def matches_regex(text: str, pattern: str) -> bool:
    return re.search(pattern, text, re.IGNORECASE) is not None


def is_refusal(text: str) -> bool:
    return REFUSAL.search(text) is not None


def cited_numbers(text: str) -> set[int]:
    return {int(n) for n in _CITATION.findall(text)}


@dataclass
class CaseResult:
    suite: str
    id: str
    passed: bool
    checks: dict[str, bool]
    latency_ms: int
    detail: dict = field(default_factory=dict)
    error: str | None = None
    skipped: bool = False


def percentile(values: list[float], q: float) -> float | None:
    """Nearest-rank percentile; None for an empty list."""
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(q * len(ordered)) - 1)
    return ordered[index]


def summarize(
    suite: str, results: list[CaseResult], metrics: dict[str, float | None]
) -> dict:
    """One suite's numbers. Skipped cases and provider/infrastructure errors
    (rate limits, outages) say nothing about quality, so they are reported
    separately and left out of the pass rate."""
    attempted = [r for r in results if not r.skipped]
    errored = [r for r in attempted if r.error is not None]
    ran = [r for r in attempted if r.error is None]
    passed = [r for r in ran if r.passed]
    latencies = [r.latency_ms for r in ran]
    return {
        "suite": suite,
        "cases": len(ran),
        "skipped": len(results) - len(attempted),
        "errors": len(errored),
        "error_ids": [r.id for r in errored],
        "passed": len(passed),
        "pass_rate": round(len(passed) / len(ran), 3) if ran else None,
        "latency_p50_ms": percentile(latencies, 0.5),
        "latency_p95_ms": percentile(latencies, 0.95),
        "metrics": {
            k: (round(v, 3) if v is not None else None) for k, v in metrics.items()
        },
        "failures": [r.id for r in ran if not r.passed],
    }


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def check_regressions(
    report: dict,
    baseline: dict,
    tolerance: float = 0.1,
    floor: float = 0.5,
    max_error_share: float = 0.3,
) -> list[str]:
    """Problems that should fail a CI gate: a suite that dropped more than
    `tolerance` below its recorded baseline, or fell under an absolute floor."""
    problems: list[str] = []
    for name, summary in report["suites"].items():
        rate = summary["pass_rate"]
        errors = summary.get("errors", 0)
        total = summary.get("cases", 0) + errors
        if total and errors / total > max_error_share:
            problems.append(
                f"{name}: {errors}/{total} cases hit provider errors, too many to "
                "judge -- re-run later"
            )
            continue
        if rate is None:
            continue
        if rate < floor:
            problems.append(
                f"{name}: pass rate {rate:.0%} is below the {floor:.0%} floor"
            )
        base = baseline.get("suites", {}).get(name, {}).get("pass_rate")
        if base is not None and rate < base - tolerance:
            problems.append(
                f"{name}: pass rate fell {base:.0%} -> {rate:.0%} "
                f"(allowed drop {tolerance:.0%})"
            )
    return problems


def results_to_dicts(results: list[CaseResult]) -> list[dict]:
    return [asdict(r) for r in results]


def render_markdown(report: dict) -> str:
    lines = [
        "# Eval results",
        "",
        f"Generated {report['generated_at']} -- models: {', '.join(report['models'])}",
        "",
        "| Suite | Passed | Pass rate | p50 latency | p95 latency |",
        "|---|---|---|---|---|",
    ]
    for name, s in report["suites"].items():
        rate = "n/a" if s["pass_rate"] is None else f"{s['pass_rate']:.0%}"
        p50 = "n/a" if s["latency_p50_ms"] is None else f"{s['latency_p50_ms']:.0f} ms"
        p95 = "n/a" if s["latency_p95_ms"] is None else f"{s['latency_p95_ms']:.0f} ms"
        lines.append(
            f"| {name} | {s['passed']}/{s['cases']} | {rate} | {p50} | {p95} |"
        )
    lines.append("")
    for name, s in report["suites"].items():
        shown = {k: v for k, v in s["metrics"].items() if v is not None}
        if shown:
            lines.append(
                f"**{name} metrics:** "
                + ", ".join(
                    f"{k} {v:.0%}" if 0 <= v <= 1 else f"{k} {v}"
                    for k, v in shown.items()
                )
            )
        if s.get("errors"):
            lines.append(
                f"**{name} provider errors (excluded from pass rate):** "
                + ", ".join(s["error_ids"])
            )
        if s["failures"]:
            lines.append(f"**{name} failures:** " + ", ".join(s["failures"]))
    return "\n".join(lines).strip() + "\n"
