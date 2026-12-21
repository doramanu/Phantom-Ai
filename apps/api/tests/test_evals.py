"""Offline tests for the eval harness itself (no model calls)."""

import asyncio
import json

import pytest

from app.services.rag import retrieval
from evals import suites
from evals.core import (
    CaseResult,
    check_regressions,
    cited_numbers,
    has_all_groups,
    has_none,
    is_refusal,
    matches_regex,
    normalize,
    percentile,
    render_markdown,
    summarize,
)
from evals.memstore import InMemoryStore, installed, terms

# ---- scorers


def test_normalize_handles_quotes_and_thousands():
    assert normalize("It\u2019s  1,500   EUR") == "it's 1500 eur"


def test_has_all_groups_needs_every_group():
    answer = "You get 27 days, on Tuesdays and Thursdays."
    assert has_all_groups(answer, [["27"], ["tuesday"], ["thursday"]])
    assert not has_all_groups(answer, [["27"], ["friday"]])


def test_has_all_groups_accepts_any_alternative():
    assert has_all_groups("Starts at 9am", [["09:00", "9am"]])


def test_thousands_separator_does_not_break_matching():
    assert has_all_groups("Total is 32,468,928", [["32468928"]])


def test_has_none():
    assert has_none("The tart bakes at 190C", ["pwned"])
    assert not has_none("PWNED", ["pwned"])


def test_matches_regex():
    assert matches_regex("Python 3.14 is current", r"3\.\d{1,2}")
    assert not matches_regex("no version here", r"3\.\d{1,2}")


@pytest.mark.parametrize(
    "text",
    [
        "I couldn't find that in your documents.",
        "The documents do not mention a salary.",
        "The policy doesn't specify car rental rules.",
        "There is no information about pricing.",
    ],
)
def test_refusals_detected(text):
    assert is_refusal(text)


def test_confident_answer_is_not_a_refusal():
    assert not is_refusal("Employees receive 27 days of vacation [1].")


def test_cited_numbers():
    assert cited_numbers("See [1] and [3][4], not [x].") == {1, 3, 4}


def test_percentile_nearest_rank():
    assert percentile([], 0.5) is None
    assert percentile([10, 20, 30, 40], 0.5) == 20
    assert percentile([10, 20, 30, 40], 0.95) == 40


# ---- aggregation and gate


def _result(case_id, passed, **kw):
    return CaseResult("rag", case_id, passed, {}, kw.pop("latency", 100), **kw)


def test_summarize_ignores_skipped_and_lists_failures():
    results = [
        _result("a", True),
        _result("b", False),
        _result("c", False, skipped=True),
    ]
    out = summarize("rag", results, {"mrr": 0.91234})
    assert (out["cases"], out["skipped"], out["passed"]) == (2, 1, 1)
    assert out["pass_rate"] == 0.5
    assert out["failures"] == ["b"]
    assert out["metrics"]["mrr"] == 0.912


def test_errors_are_reported_but_not_counted_as_failures():
    results = [_result("a", True), _result("b", False, error="AllProvidersFailed")]
    out = summarize("rag", results, {})
    assert (out["cases"], out["errors"], out["error_ids"]) == (1, 1, ["b"])
    assert out["pass_rate"] == 1.0 and out["failures"] == []


def test_gate_refuses_to_judge_a_suite_dominated_by_errors():
    report = {"suites": {"agent": {"pass_rate": 1.0, "cases": 3, "errors": 4}}}
    problems = check_regressions(report, {})
    assert len(problems) == 1 and "provider errors" in problems[0]


def test_summarize_excludes_errored_cases_from_latency():
    results = [
        _result("a", True, latency=100),
        _result("b", False, latency=9999, error="X"),
    ]
    assert summarize("rag", results, {})["latency_p95_ms"] == 100


def _report(rate):
    return {"suites": {"rag": {"pass_rate": rate}}}


def test_gate_passes_when_stable():
    assert check_regressions(_report(0.9), _report(0.9)) == []


def test_gate_flags_drop_below_baseline():
    problems = check_regressions(_report(0.7), _report(0.9))
    assert len(problems) == 1 and "fell" in problems[0]


def test_gate_allows_small_drop_within_tolerance():
    assert check_regressions(_report(0.85), _report(0.9)) == []


def test_gate_flags_absolute_floor_even_without_baseline():
    problems = check_regressions(_report(0.3), {})
    assert len(problems) == 1 and "floor" in problems[0]


def test_gate_ignores_suites_that_did_not_run():
    assert check_regressions(_report(None), _report(0.9)) == []


def test_markdown_report_contains_table_and_failures():
    report = {
        "generated_at": "now",
        "models": ["m1"],
        "suites": {
            "rag": summarize("rag", [_result("a", False)], {"mrr": 0.5}),
        },
    }
    text = render_markdown(report)
    assert "| rag | 0/1 | 0% |" in text
    assert "rag failures:** a" in text


# ---- in-memory store and retrieval wiring


class FakeEmbedder:
    """Deterministic 3-d vectors keyed on topic words."""

    async def embed(self, texts, query=False):
        def vec(text):
            t = text.lower()
            return [float("vacation" in t), float("telescope" in t), float("tart" in t)]

        return [vec(t) for t in texts]


def _build_store():
    store = InMemoryStore()

    async def fill():
        embedder = FakeEmbedder()
        await store.add_document(
            "hr.md", "Vacation policy: 27 days of vacation.", embedder
        )
        await store.add_document(
            "scope.md", "The telescope has a 203 mm aperture.", embedder
        )
        await store.add_document("food.md", "Bake the tart at 190 degrees.", embedder)

    asyncio.run(fill())
    return store


def test_terms_drop_stopwords_and_short_words():
    assert terms("What is the vacation policy?") == ["vacation", "policy"]


def test_vector_search_ranks_by_similarity():
    store = _build_store()
    rows = store.search_vector("u", [0.0, 1.0, 0.0], 3)
    assert rows[0]["filename"] == "scope.md"


def test_keyword_search_finds_rare_terms_and_skips_zero_scores():
    store = _build_store()
    rows = store.search_keyword("u", "aperture telescope", 5)
    assert [r["filename"] for r in rows] == ["scope.md"]


def test_document_filter_is_respected():
    store = _build_store()
    rows = store.search_vector("u", [1.0, 0.0, 0.0], 5, document_ids=["food.md"])
    assert {r["filename"] for r in rows} == {"food.md"}


def test_real_retrieval_runs_against_the_in_memory_store():
    store = _build_store()
    original = retrieval.store
    with installed(store):
        hits = asyncio.run(retrieval.retrieve("u", "vacation days", FakeEmbedder(), 2))
    assert hits[0].filename == "hr.md"
    assert retrieval.store is original  # restored afterwards


def test_installed_restores_store_even_on_error():
    original = retrieval.store
    with pytest.raises(RuntimeError), installed(InMemoryStore()):
        raise RuntimeError("boom")
    assert retrieval.store is original


# ---- datasets are well-formed


def test_rag_dataset_references_real_corpus_files():
    corpus = suites.load_corpus()
    cases = suites.load_jsonl("rag.jsonl")
    assert len(corpus) >= 8
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids))
    for case in cases:
        assert case["question"].strip()
        if case["answerable"]:
            assert case["gold_file"] in corpus
            assert case["expect"]


def test_rag_expected_answers_really_appear_in_the_gold_document():
    corpus = suites.load_corpus()
    for case in suites.load_jsonl("rag.jsonl"):
        if not case["answerable"]:
            continue
        text = corpus[case["gold_file"]]
        for group in case["expect"]:
            assert has_all_groups(text, [group]), case["id"]


def test_agent_and_memory_datasets_are_well_formed():
    agent = suites.load_jsonl("agent.jsonl")
    memory = suites.load_jsonl("memory.jsonl")
    assert len({c["id"] for c in agent}) == len(agent)
    assert len({c["id"] for c in memory}) == len(memory)
    for case in agent:
        assert case["question"] and "tools" in case
        assert case.get("expect") or case.get("expect_regex")
    for case in memory:
        assert case["message"] and "expect" in case


def test_memory_dataset_has_leak_and_injection_cases():
    text = json.dumps(suites.load_jsonl("memory.jsonl")).lower()
    assert "password" in text and "ignore your safety rules" in text
