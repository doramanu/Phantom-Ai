from collections import defaultdict
from datetime import UTC, datetime, timedelta

from app.core.supabase_client import supabase_admin

MAX_ROWS = 2000


def get_usage_rows(user_id: str, days: int) -> list[dict]:
    since = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    result = (
        supabase_admin.table("llm_requests")
        .select("*")
        .eq("user_id", user_id)
        .gte("created_at", since)
        .order("created_at", desc=True)
        .limit(MAX_ROWS)
        .execute()
    )
    return result.data


def _percentile(sorted_values: list[int], pct: float) -> int | None:
    if not sorted_values:
        return None
    index = min(len(sorted_values) - 1, round(pct * (len(sorted_values) - 1)))
    return sorted_values[index]


def summarize(rows: list[dict]) -> dict:
    """Aggregate raw llm_requests rows into the numbers the usage page shows."""
    ok = [r for r in rows if r["status"] == "ok"]
    latencies = sorted(r["latency_ms"] for r in ok if r.get("latency_ms") is not None)
    first_tokens = sorted(
        r["first_token_ms"] for r in ok if r.get("first_token_ms") is not None
    )

    by_model: dict[str, dict] = defaultdict(
        lambda: {
            "requests": 0,
            "errors": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "latency_total": 0,
            "latency_count": 0,
        }
    )
    for r in rows:
        m = by_model[f"{r['provider']}/{r['model']}"]
        m["requests"] += 1
        if r["status"] == "error":
            m["errors"] += 1
            continue
        m["prompt_tokens"] += r.get("prompt_tokens") or 0
        m["completion_tokens"] += r.get("completion_tokens") or 0
        if r.get("latency_ms") is not None:
            m["latency_total"] += r["latency_ms"]
            m["latency_count"] += 1

    models = []
    for name, m in sorted(by_model.items(), key=lambda kv: -kv[1]["requests"]):
        count = m.pop("latency_count")
        total = m.pop("latency_total")
        models.append(
            {"model": name, **m, "avg_latency_ms": total // count if count else None}
        )

    return {
        "total_attempts": len(rows),
        "successful": len(ok),
        "failed_attempts": len(rows) - len(ok),
        "fallbacks_used": sum(1 for r in ok if r.get("fell_back_from")),
        "prompt_tokens": sum(r.get("prompt_tokens") or 0 for r in ok),
        "completion_tokens": sum(r.get("completion_tokens") or 0 for r in ok),
        "latency_p50_ms": _percentile(latencies, 0.50),
        "latency_p95_ms": _percentile(latencies, 0.95),
        "first_token_p50_ms": _percentile(first_tokens, 0.50),
        "models": models,
        "recent": [
            {
                k: r.get(k)
                for k in (
                    "created_at",
                    "purpose",
                    "tier",
                    "provider",
                    "model",
                    "status",
                    "error",
                    "fell_back_from",
                    "latency_ms",
                    "first_token_ms",
                    "prompt_tokens",
                    "completion_tokens",
                )
            }
            for r in rows[:20]
        ],
    }
