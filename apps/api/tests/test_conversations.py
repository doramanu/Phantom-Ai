from unittest.mock import MagicMock

from app.services.chat import conversations


def _fake_supabase(data):
    """Supabase's query builder is chainable; every step returns itself."""
    chain = MagicMock()
    for step in ("table", "select", "eq", "limit"):
        getattr(chain, step).return_value = chain
    chain.execute.return_value = MagicMock(data=data)
    return chain


def test_user_owns_conversation_true(monkeypatch):
    chain = _fake_supabase([{"id": "c1"}])
    monkeypatch.setattr(conversations, "supabase_admin", chain)

    assert conversations.user_owns_conversation("c1", "u1") is True
    # must filter on BOTH conversation id and user id
    assert [c.args for c in chain.eq.call_args_list] == [
        ("id", "c1"),
        ("user_id", "u1"),
    ]


def test_user_owns_conversation_false_when_no_row(monkeypatch):
    monkeypatch.setattr(conversations, "supabase_admin", _fake_supabase([]))

    assert conversations.user_owns_conversation("c1", "someone-else") is False
