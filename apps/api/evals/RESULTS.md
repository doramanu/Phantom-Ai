# Eval results

Generated 2026-12-21 15:57 UTC -- models: qwen/qwen3.8-27b, qwen/qwen3.8-27b, gemini-flash-latest, gemini-flash-lite-latest

| Suite | Passed | Pass rate | p50 latency | p95 latency |
|---|---|---|---|---|
| rag | 14/14 | 100% | 3008 ms | 14524 ms |
| agent | 4/4 | 100% | 8625 ms | 30214 ms |
| memory | 10/10 | 100% | 1813 ms | 5040 ms |

**rag metrics:** hit@3 100%, mrr 100%, citation_rate 100%, refusal_rate 100%, faithfulness 100%
**agent metrics:** tool_choice_accuracy 100%, answer_accuracy 100%
**agent provider errors (excluded from pass rate):** agent-docs-vacation, agent-docs-failover, agent-docs-then-math
**memory metrics:** fact_recall 100%, stays_quiet 100%, no_leaks 100%
**memory provider errors (excluded from pass rate):** mem-transient
