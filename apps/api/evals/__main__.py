"""Run the evals:  uv run python -m evals [--suite rag|agent|memory|all] [options]

Needs the real GROQ_API_KEY / GEMINI_API_KEY (and the Supabase variables the app
config requires -- dummy values are fine, the evals never touch the database).
Writes evals/reports/latest.json and evals/RESULTS.md."""

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import settings
from app.services.llm.factory import build_router
from app.services.rag.embeddings import get_embedder
from evals import suites
from evals.core import check_regressions, render_markdown, results_to_dicts
from evals.memstore import InMemoryStore, installed

ROOT = Path(__file__).parent


class NullRecorder:
    """Evals must not write usage logs to the database."""

    async def record(self, log) -> None:
        return None


async def run(args: argparse.Namespace) -> dict:
    router = build_router(NullRecorder())
    router.record_in_background = False
    embedder = get_embedder()
    wanted = ["rag", "agent", "memory"] if args.suite == "all" else [args.suite]

    store = InMemoryStore()
    if {"rag", "agent"} & set(wanted):
        corpus = suites.load_corpus()
        for filename, text in corpus.items():
            await store.add_document(filename, text, embedder)
        print(f"Indexed {len(corpus)} documents ({len(store.rows)} chunks).")

    summaries: dict[str, dict] = {}
    all_cases: list[dict] = []
    with installed(store):
        for name in wanted:
            cases = suites.load_jsonl(f"{name}.jsonl")
            if args.limit:
                cases = cases[: args.limit]
            print(f"\n== {name} ({len(cases)} cases)")
            if name == "rag":
                results, metrics = await suites.run_rag(
                    cases,
                    router,
                    embedder,
                    judge=not args.no_judge,
                    delay=args.delay,
                    top_k=args.top_k,
                )
            elif name == "agent":
                results, metrics = await suites.run_agent_suite(
                    cases,
                    router,
                    embedder,
                    offline=args.offline,
                    delay=args.delay,
                    top_k=args.top_k,
                )
            else:
                results, metrics = await suites.run_memory(
                    cases, router, delay=args.delay
                )
            for r in results:
                mark = "skip" if r.skipped else ("PASS" if r.passed else "FAIL")
                note = f"  ({r.error})" if r.error else ""
                print(f"  {mark}  {r.id:<24} {r.latency_ms:>6} ms{note}")
            summaries[name] = suites.summarize_suite(name, results, metrics)
            all_cases += results_to_dicts(results)

    return {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "models": [
            settings.GROQ_FAST_MODEL,
            settings.GROQ_SMART_MODEL,
            settings.GEMINI_MODEL,
            settings.GEMINI_FALLBACK_MODEL,
        ],
        "suites": summaries,
        "cases": all_cases,
    }


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m evals")
    parser.add_argument(
        "--suite", choices=["rag", "agent", "memory", "all"], default="all"
    )
    parser.add_argument("--top-k", type=int, default=suites.DEFAULT_TOP_K)
    parser.add_argument("--limit", type=int, default=0, help="only the first N cases")
    parser.add_argument("--no-judge", action="store_true", help="skip the LLM judge")
    parser.add_argument("--offline", action="store_true", help="skip web-search cases")
    parser.add_argument(
        "--delay", type=float, default=0.5, help="seconds between cases"
    )
    parser.add_argument("--check", action="store_true", help="fail on regressions")
    parser.add_argument("--save-baseline", action="store_true")
    args = parser.parse_args()

    report = asyncio.run(run(args))

    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "latest.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    markdown = render_markdown(report)
    (ROOT / "RESULTS.md").write_text(markdown, encoding="utf-8")
    print("\n" + markdown)

    baseline_path = ROOT / "baseline.json"
    if args.save_baseline:
        baseline_path.write_text(
            json.dumps({"suites": report["suites"]}, indent=2), encoding="utf-8"
        )
        print(f"Baseline saved to {baseline_path}")
    if args.check:
        baseline = (
            json.loads(baseline_path.read_text(encoding="utf-8"))
            if baseline_path.exists()
            else {}
        )
        problems = check_regressions(report, baseline)
        for problem in problems:
            print(f"REGRESSION: {problem}")
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
