from types import SimpleNamespace

from app.services.llm.gemini_provider import GeminiProvider
from app.services.llm.groq_provider import GroqProvider


async def _aiter(items):
    for item in items:
        yield item


def _groq_chunk(text=None, usage=None, x_groq_usage=None):
    choices = [SimpleNamespace(delta=SimpleNamespace(content=text))] if text else []
    return SimpleNamespace(
        choices=choices,
        usage=usage,
        x_groq=SimpleNamespace(usage=x_groq_usage) if x_groq_usage else None,
    )


async def test_groq_streams_text_and_reads_usage_from_x_groq():
    provider = GroqProvider("test-model")

    async def create(**kwargs):
        assert kwargs["model"] == "test-model" and kwargs["stream"] is True
        return _aiter(
            [
                _groq_chunk("Hel"),
                _groq_chunk("lo"),
                _groq_chunk(
                    x_groq_usage=SimpleNamespace(prompt_tokens=7, completion_tokens=2)
                ),
            ]
        )

    provider.client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )

    text = "".join([c async for c in provider.stream_chat([])])

    assert text == "Hello"
    assert (provider.usage.prompt_tokens, provider.usage.completion_tokens) == (7, 2)


async def test_gemini_maps_roles_system_prompt_and_usage():
    provider = GeminiProvider("test-model")
    captured = {}

    async def generate_content_stream(**kwargs):
        captured.update(kwargs)
        return _aiter(
            [
                SimpleNamespace(text="Hi", usage_metadata=None),
                SimpleNamespace(
                    text=" there",
                    usage_metadata=SimpleNamespace(
                        prompt_token_count=9, candidates_token_count=3
                    ),
                ),
            ]
        )

    provider.client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(generate_content_stream=generate_content_stream)
        )
    )

    messages = [
        {"role": "system", "content": "Be brief."},
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "hey"},
        {"role": "user", "content": "bye"},
    ]
    text = "".join([c async for c in provider.stream_chat(messages)])

    assert text == "Hi there"
    assert [c.role for c in captured["contents"]] == ["user", "model", "user"]
    assert captured["config"].system_instruction == "Be brief."
    assert (provider.usage.prompt_tokens, provider.usage.completion_tokens) == (9, 3)
