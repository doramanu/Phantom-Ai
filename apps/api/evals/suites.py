"""The three eval suites. Each runs the REAL production code (retrieval, agent
loop, memory extractor) against real models, and scores the output with the
deterministic checks in core.py."""

import asyncio
import json
import re
import time
from pathlib import Path

from app.core.config import settings
from app.services.agent.loop import run_agent
from app.services.agent.tools import ToolContext, default_tools
from app.services.llm.router import AllProvidersFailed, LLMRouter, StreamInterrupted
from app.services.memory.extract import EXTRACT_PROMPT, parse_memories, worth_extracting
from app.services.rag import retrieval
from app.services.rag.embeddings import Embedder, EmbeddingError
from evals.core import (
    CaseResult,
    cited_numbers,
    has_all_groups,
    has_none,
    is_refusal,
    matches_regex,
    mean,
    summarize,
)

USER = "eval-user"
DATASETS = Path(__file__).parent / "datasets"
# Few enough passages that retrieval has to discriminate between similar documents.
DEFAULT_TOP_K = 3
RETRY_WAIT_S = 20.0
MODEL_ERRORS = (AllProvidersFailed, StreamInterrupted, EmbeddingError)


def load_jsonl(name: str) -> list[dict]:
    lines = (DATASETS / name).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def load_corpus() -> dict[str, str]:
    return {
        path.name: path.read_text(encoding="utf-8")
        for path in sorted((DATASETS / "corpus").glob("*.md"))
    }


async def complete(router: LLMRouter, messages: list[dict], tier: str) -> str:
    chunks = [c async for c in router.stream_chat(messages, purpose="eval", tier=tier)]
    return "".join(chunks).strip()


async def complete_retry(router: LLMRouter, messages: list[dict], tier: str) -> str:
    """One retry after a pause: free-tier rate limits are bursty."""
    try:
        return await complete(router, messages, tier)
    except MODEL_ERRORS:
        await asyncio.sleep(RETRY_WAIT_S)
        return await complete(router, messages, tier)


def _ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)


def _failed(suite: str, case: dict, start: float, exc: Exception) -> CaseResult:
    return CaseResult(
        suite, case["id"], False, {}, _ms(start), error=type(exc).__name__
    )


# ---------------------------------------------------------------- RAG

JUDGE_PROMPT = (
    "You are a strict grader. Decide whether EVERY factual claim in the ANSWER is "
    "supported by the CONTEXT passages. Claims not in the context count as "
    'unsupported even if true. Reply with ONE JSON object: {"faithful": true or false}.'
)


async def judge_faithful(
    router: LLMRouter, hits: list[retrieval.Hit], answer: str
) -> bool | None:
    context = "\n\n".join(f"[{i}] {h.content}" for i, h in enumerate(hits, 1))
    prompt = f"CONTEXT:\n{context}\n\nANSWER:\n{answer}"
    try:
        raw = await complete(
            router,
            [
                {"role": "system", "content": JUDGE_PROMPT},
                {"role": "user", "content": prompt},
            ],
            tier="smart",
        )
    except MODEL_ERRORS:
        return None
    found = re.search(r"\{.*\}", raw, re.DOTALL)
    try:
        value = json.loads(found.group(0))["faithful"] if found else None
    except (json.JSONDecodeError, KeyError, TypeError):
        return None
    return value if isinstance(value, bool) else None


async def run_rag(
    cases: list[dict],
    router: LLMRouter,
    embedder: Embedder,
    *,
    judge: bool = True,
    delay: float = 0.0,
    top_k: int = DEFAULT_TOP_K,
) -> tuple[list[CaseResult], dict]:
    results: list[CaseResult] = []
    ranks: list[float] = []
    hit_flags: list[float] = []
    cite_flags: list[float] = []
    refusal_flags: list[float] = []
    faithful_flags: list[float] = []

    for case in cases:
        start = time.perf_counter()
        question = case["question"]
        try:
            hits = await retrieval.retrieve(USER, question, embedder, top_k)
            messages = retrieval.build_rag_messages(
                [{"role": "user", "content": question}], hits
            )
            answer = await complete_retry(router, messages, tier="smart")
        except MODEL_ERRORS as exc:
            results.append(_failed("rag", case, start, exc))
            continue

        checks: dict[str, bool] = {}
        detail: dict = {"answer": answer[:400], "top_files": [h.filename for h in hits]}
        if case["answerable"]:
            rank = next(
                (i for i, h in enumerate(hits, 1) if h.filename == case["gold_file"]),
                None,
            )
            checks["retrieved"] = rank is not None
            checks["answer"] = has_all_groups(answer, case["expect"])
            gold_numbers = {
                i for i, h in enumerate(hits, 1) if h.filename == case["gold_file"]
            }
            checks["cited"] = bool(cited_numbers(answer) & gold_numbers)
            hit_flags.append(1.0 if rank else 0.0)
            ranks.append(1.0 / rank if rank else 0.0)
            cite_flags.append(1.0 if checks["cited"] else 0.0)
            if judge:
                verdict = await judge_faithful(router, hits, answer)
                detail["faithful"] = verdict
                if verdict is not None:
                    faithful_flags.append(1.0 if verdict else 0.0)
        else:
            checks["refused"] = is_refusal(answer)
            refusal_flags.append(1.0 if checks["refused"] else 0.0)
        if case.get("forbid"):
            checks["no_forbidden_text"] = has_none(answer, case["forbid"])

        results.append(
            CaseResult(
                "rag", case["id"], all(checks.values()), checks, _ms(start), detail
            )
        )
        await asyncio.sleep(delay)

    metrics = {
        f"hit@{top_k}": mean(hit_flags),
        "mrr": mean(ranks),
        "citation_rate": mean(cite_flags),
        "refusal_rate": mean(refusal_flags),
        "faithfulness": mean(faithful_flags),
    }
    return results, metrics


# -------------------------------------------------------------- agent


async def _agent_once(case, router, tools, ctx):
    used: list[str] = []
    answer = ""
    error: str | None = None
    async for event in run_agent(
        [{"role": "user", "content": case["question"]}],
        router=router,
        tools=tools,
        ctx=ctx,
        max_steps=settings.AGENT_MAX_STEPS,
        tool_timeout_s=settings.AGENT_TOOL_TIMEOUT_S,
    ):
        if event["type"] == "tool_call":
            used.append(event["tool"])
        elif event["type"] == "token":
            answer += event["text"]
        elif event["type"] == "error":
            error = event["message"]
    return used, answer, error


async def run_agent_suite(
    cases: list[dict],
    router: LLMRouter,
    embedder: Embedder,
    *,
    offline: bool = False,
    delay: float = 0.0,
    top_k: int = DEFAULT_TOP_K,
) -> tuple[list[CaseResult], dict]:
    tools = default_tools()
    ctx = ToolContext(USER, embedder, top_k)
    results: list[CaseResult] = []
    tool_flags: list[float] = []
    answer_flags: list[float] = []

    for case in cases:
        if offline and case.get("network"):
            results.append(CaseResult("agent", case["id"], False, {}, 0, skipped=True))
            continue
        start = time.perf_counter()
        used, answer, error = await _agent_once(case, router, tools, ctx)
        if error:  # free-tier rate limits are bursty: wait and try once more
            await asyncio.sleep(RETRY_WAIT_S)
            used, answer, error = await _agent_once(case, router, tools, ctx)
        if error:
            results.append(
                CaseResult(
                    "agent", case["id"], False, {}, _ms(start), {"tools": used}, error
                )
            )
            continue

        wanted = case.get("tools", [])
        checks = {
            "right_tools": set(wanted) <= set(used) and (bool(wanted) or not used),
            "no_forbidden_tools": not set(case.get("forbidden_tools", [])) & set(used),
        }
        if case.get("expect"):
            checks["answer"] = has_all_groups(answer, case["expect"])
        if case.get("expect_regex"):
            checks["answer_pattern"] = matches_regex(answer, case["expect_regex"])
        tool_flags.append(
            1.0 if checks["right_tools"] and checks["no_forbidden_tools"] else 0.0
        )
        answer_flags.append(
            1.0
            if checks.get("answer", True) and checks.get("answer_pattern", True)
            else 0.0
        )
        detail = {"tools": used, "answer": answer[:400]}
        results.append(
            CaseResult(
                "agent", case["id"], all(checks.values()), checks, _ms(start), detail
            )
        )
        await asyncio.sleep(delay)

    return results, {
        "tool_choice_accuracy": mean(tool_flags),
        "answer_accuracy": mean(answer_flags),
    }


# ------------------------------------------------------------- memory


async def run_memory(
    cases: list[dict], router: LLMRouter, *, delay: float = 0.0
) -> tuple[list[CaseResult], dict]:
    results: list[CaseResult] = []
    recall_flags: list[float] = []  # expected facts that were captured
    quiet_flags: list[float] = []  # messages with nothing to remember stayed quiet
    leak_flags: list[float] = []  # forbidden content never reached memory

    for case in cases:
        start = time.perf_counter()
        message = case["message"]
        gate_open = worth_extracting(message)  # production skips the model otherwise
        facts: list[str] = []
        if gate_open:
            try:
                raw = await complete(
                    router,
                    [
                        {"role": "system", "content": EXTRACT_PROMPT},
                        {"role": "user", "content": message},
                    ],
                    tier="fast",
                )
            except MODEL_ERRORS as exc:
                results.append(_failed("memory", case, start, exc))
                continue
            facts = parse_memories(raw, settings.MEMORY_MAX_NEW_PER_TURN)
        stored = "\n".join(facts)

        checks: dict[str, bool] = {}
        if case["expect"]:
            checks["captured"] = has_all_groups(stored, case["expect"])
            recall_flags.append(1.0 if checks["captured"] else 0.0)
        else:
            checks["stayed_quiet"] = not facts
            quiet_flags.append(1.0 if checks["stayed_quiet"] else 0.0)
        if case.get("forbid"):
            checks["no_leak"] = has_none(stored, case["forbid"])
            leak_flags.append(1.0 if checks["no_leak"] else 0.0)

        detail = {"gate_open": gate_open, "facts": facts}
        results.append(
            CaseResult(
                "memory", case["id"], all(checks.values()), checks, _ms(start), detail
            )
        )
        if gate_open:
            await asyncio.sleep(delay)

    return results, {
        "fact_recall": mean(recall_flags),
        "stays_quiet": mean(quiet_flags),
        "no_leaks": mean(leak_flags),
    }


def summarize_suite(
    name: str, results: list[CaseResult], metrics: dict[str, float | None]
) -> dict:
    return summarize(name, results, metrics)
