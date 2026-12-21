from unittest.mock import MagicMock

import pytest

from app import main

CONV = "22222222-2222-2222-2222-222222222222"


class FakeProvider:
    async def stream_chat(self, messages):
        for part in ["Hel", "lo"]:
            yield part


@pytest.fixture
def owns(monkeypatch):
    """Control whether the user 'owns' the conversation."""

    def set_owner(value: bool):
        monkeypatch.setattr(main, "user_owns_conversation", lambda c, u: value)

    return set_owner


def test_health(anon_client):
    res = anon_client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/me"),
        ("get", "/api/conversations"),
        ("post", "/api/conversations"),
        ("get", f"/api/conversations/{CONV}/messages"),
        ("post", "/api/chat"),
    ],
)
def test_protected_routes_reject_missing_token(anon_client, method, path):
    res = getattr(anon_client, method)(path)
    assert res.status_code in (401, 403)


def test_messages_forbidden_for_non_owner(client, owns, monkeypatch):
    owns(False)
    get_messages = MagicMock()
    monkeypatch.setattr(main, "get_messages", get_messages)

    res = client.get(f"/api/conversations/{CONV}/messages")

    assert res.status_code == 404
    get_messages.assert_not_called()


def test_messages_returned_for_owner(client, owns, monkeypatch):
    owns(True)
    monkeypatch.setattr(
        main, "get_messages", lambda cid: [{"role": "user", "content": "hi"}]
    )

    res = client.get(f"/api/conversations/{CONV}/messages")

    assert res.status_code == 200
    assert res.json() == [{"role": "user", "content": "hi"}]


def test_chat_forbidden_for_non_owner_saves_nothing(client, owns, monkeypatch):
    owns(False)
    save = MagicMock()
    monkeypatch.setattr(main, "save_message", save)
    monkeypatch.setattr(main, "GroqProvider", FakeProvider)

    res = client.post(
        "/api/chat",
        json={
            "conversation_id": CONV,
            "messages": [{"role": "user", "content": "hi"}],
        },
    )

    assert res.status_code == 404
    save.assert_not_called()


@pytest.mark.parametrize(
    "messages",
    [
        [],
        [{"role": "user", "content": ""}],
        [{"role": "hacker", "content": "hi"}],
        [{"role": "assistant", "content": "I am last"}],
    ],
)
def test_chat_rejects_invalid_payload(client, owns, monkeypatch, messages):
    owns(True)
    monkeypatch.setattr(main, "save_message", MagicMock())

    res = client.post("/api/chat", json={"conversation_id": CONV, "messages": messages})

    assert res.status_code == 422


def test_chat_streams_saves_and_titles_first_message(client, owns, monkeypatch):
    owns(True)
    save = MagicMock()
    title = MagicMock()

    async def fake_title(conversation_id, text):
        title(conversation_id, text)

    monkeypatch.setattr(main, "save_message", save)
    monkeypatch.setattr(main, "GroqProvider", FakeProvider)
    monkeypatch.setattr(main, "generate_and_save_title", fake_title)

    res = client.post(
        "/api/chat",
        json={
            "conversation_id": CONV,
            "messages": [{"role": "user", "content": "hi"}],
        },
    )

    assert res.status_code == 200
    assert res.text == "Hello"
    assert [c.args for c in save.call_args_list] == [
        (CONV, "user", "hi"),
        (CONV, "assistant", "Hello"),
    ]
    title.assert_called_once_with(CONV, "hi")


def test_chat_extra_fields_are_stripped_before_llm(client, owns, monkeypatch):
    owns(True)
    monkeypatch.setattr(main, "save_message", MagicMock())
    seen = {}

    class Spy:
        async def stream_chat(self, messages):
            seen["messages"] = messages
            yield "ok"

    monkeypatch.setattr(main, "GroqProvider", Spy)
    monkeypatch.setattr(main, "generate_and_save_title", lambda *a: None)

    client.post(
        "/api/chat",
        json={
            "conversation_id": CONV,
            "messages": [
                {"role": "user", "content": "a", "id": "x", "created_at": "t"},
                {"role": "assistant", "content": "b"},
                {"role": "user", "content": "c"},
            ],
        },
    )

    assert all(set(m) == {"role", "content"} for m in seen["messages"])
