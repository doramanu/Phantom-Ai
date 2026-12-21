from app.services.usage import summarize


def row(provider="groq", model="m", status="ok", latency=100, **extra):
    return {
        "provider": provider,
        "model": model,
        "status": status,
        "latency_ms": latency,
        "first_token_ms": 30,
        "prompt_tokens": 10,
        "completion_tokens": 5,
        **extra,
    }


def test_summarize_empty():
    out = summarize([])
    assert out["total_attempts"] == 0
    assert out["latency_p50_ms"] is None
    assert out["models"] == [] and out["recent"] == []


def test_summarize_counts_tokens_failures_and_fallbacks():
    rows = [
        row(latency=100),
        row(latency=300, fell_back_from="groq/m"),
        row(provider="gemini", model="g", latency=200),
        row(status="error", latency=50),
    ]

    out = summarize(rows)

    assert out["total_attempts"] == 4
    assert out["successful"] == 3
    assert out["failed_attempts"] == 1
    assert out["fallbacks_used"] == 1
    assert out["prompt_tokens"] == 30  # failed attempts are not counted
    assert out["completion_tokens"] == 15
    assert out["latency_p50_ms"] == 200
    groq = next(m for m in out["models"] if m["model"] == "groq/m")
    assert (groq["requests"], groq["errors"]) == (3, 1)
    assert groq["avg_latency_ms"] == 200


def test_summarize_recent_is_capped_and_trimmed():
    out = summarize([row() for _ in range(30)])
    assert len(out["recent"]) == 20
    assert "user_id" not in out["recent"][0]
