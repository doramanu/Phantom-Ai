# Eval results

Generated 2026-12-21 15:40 UTC -- models: qwen/qwen3.8-27b, qwen/qwen3.8-27b, gemini-flash-latest, gemini-flash-lite-latest

| Suite | Passed | Pass rate | p50 latency | p95 latency |
|---|---|---|---|---|
| rag | 13/14 | 93% | 3735 ms | 21572 ms |
| agent | 3/7 | 43% | 4395 ms | 12005 ms |
| memory | 11/11 | 100% | 1524 ms | 6746 ms |

**rag metrics:** hit@3 100%, mrr 100%, citation_rate 90%, refusal_rate 100%, faithfulness 100%
**rag failures:** rag-expenses
**agent metrics:** tool_choice_accuracy 100%, answer_accuracy 100%
**agent failures:** agent-docs-vacation, agent-docs-failover, agent-docs-then-math, agent-web
**memory metrics:** fact_recall 100%, stays_quiet 100%, no_leaks 100%
