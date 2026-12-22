import json

import pytest

from app.services.guides import statements as module
from app.services.guides.compare import Passage
from app.services.guides.statements import (
    last_version_with,
    make_batches,
    parse_statements,
    update_statements,
)
from app.services.llm.router import AllProvidersFailed

RETRY = "Failed requests are retried 3 times by default."
LIMIT = "Uploads are limited to 10 MB for each file."
PROXY = "The client reads proxy settings from the environment."


def reply(*items):
    keys = ("passage", "text", "quote")
    return json.dumps({"statements": [dict(zip(keys, i, strict=True)) for i in items]})


def test_only_statements_with_a_real_quote_are_kept():
    passages = [Passage("Failed requests are\nretried 3 times.", 4)]
    raw = "Sure!\n" + reply(
        (1, "Requests are retried 3 times.", "requests are retried 3 times"),
        (1, "Requests are retried 5 times.", "requests are retried 5 times"),
        (1, "The quote is too short.", "3 times"),
        (2, "There is no second passage.", "requests are retried 3 times"),
        (True, "A yes is not a number.", "requests are retried 3 times"),
        (1, "x" * 301, "requests are retried 3 times"),
        (1, None, None),
    )
    assert parse_statements(raw, passages) == [
        {
            "content": "Requests are retried 3 times.",
            "cited": "requests are retried 3 times",
            "page": 4,
        }
    ]


@pytest.mark.parametrize(
    "raw", ["", "no json", "{broken", '{"other": 1}', '{"statements": 5}', "[]"]
)
def test_unreadable_reply_is_not_mistaken_for_no_statements(raw):
    assert parse_statements(raw, [Passage(RETRY)]) is None
    assert parse_statements('{"statements": []}', [Passage(RETRY)]) == []


def test_batches_stay_small_and_keep_everything():
    assert [len(b) for b in make_batches([Passage("x" * 700)] * 5)] == [2, 2, 1]
    assert [len(b) for b in make_batches([Passage("x" * 30)] * 25)] == [10, 10, 5]
    assert [len(b) for b in make_batches([Passage("x" * 2000)] * 2)] == [1, 1]


def test_a_quote_is_followed_until_the_version_that_dropped_it():
    texts = {1: [RETRY], 2: ["Intro. " + RETRY], 3: [LIMIT], 4: [RETRY]}
    assert last_version_with(RETRY, 1, texts) == 2  # not revived by version 4
    assert last_version_with(LIMIT, 3, texts) == 3


class FakeStore:
    """The database, in memory."""

    def __init__(self, *versions):
        self.versions = {n: [Passage(t) for t in v] for n, v in enumerate(versions, 1)}
        self.document = {
            "current_version": 1,
            "statements_status": "working",
            "statements_version": None,
            "statements_read": None,
        }
        self.rows = []

    def get_document(self, document_id, user_id):
        return dict(self.document)

    def list_statements(self, document_id, user_id):
        return [dict(r) for r in self.rows]

    def load_passages(self, document_id, user_id, first, last):
        return {n: p for n, p in self.versions.items() if first <= n <= last}

    def set_last_version(self, ids, version):
        for row in self.rows:
            if row["id"] in ids:
                row["last_version"] = version

    def insert_statements(self, document_id, user_id, rows):
        for row in rows:
            self.rows.append({"id": len(self.rows), **row})

    def save_progress(self, document_id, version, read):
        self.document |= {"statements_version": version, "statements_read": read}

    def save_followed(self, document_id, version):
        self.document["statements_followed"] = version

    def finish_statements(self, document_id, status, note):
        self.document |= {"statements_status": status, "statements_note": note}

    def spans(self):
        return {r["cited"]: (r["first_version"], r["last_version"]) for r in self.rows}


class EchoRouter:
    """A model that states every passage it is shown."""

    def __init__(self, fail_on=None):
        self.seen, self.fail_on = [], fail_on

    async def stream_chat(self, messages, **options):
        assert options["user_id"] == "u1"
        texts = [t.split("] ", 1)[1] for t in messages[1]["content"].split("\n\n")]
        if len(self.seen) == self.fail_on:
            self.fail_on = None
            raise RuntimeError("rate limit")
        self.seen.append(texts)
        yield reply(*((n, f"Claim: {t}", t) for n, t in enumerate(texts, 1)))


@pytest.fixture
def use(monkeypatch):
    def install(*versions):
        fake = FakeStore(*versions)
        monkeypatch.setattr(module, "store", fake)
        return fake

    return install


async def test_new_version_reads_only_new_text_and_marks_changed_sources(use):
    store, model = use([RETRY, LIMIT], [LIMIT, PROXY]), EchoRouter()
    await update_statements("d1", "u1", model)
    store.document["current_version"] = 2
    await update_statements("d1", "u1", model)

    assert model.seen == [[RETRY, LIMIT], [PROXY]]
    assert store.spans() == {RETRY: (1, 1), LIMIT: (1, 2), PROXY: (2, 2)}
    assert store.document["statements_status"] == "ready"


async def test_running_again_costs_nothing(use):
    store, model = use([RETRY]), EchoRouter()
    await update_statements("d1", "u1", model)
    await update_statements("d1", "u1", model)
    assert len(model.seen) == 1 and len(store.rows) == 1


async def test_sentence_added_to_a_known_paragraph_is_read(use):
    store, model = use([RETRY], [f"{RETRY} {LIMIT}"]), EchoRouter()
    await update_statements("d1", "u1", model)
    store.document["current_version"] = 2
    await update_statements("d1", "u1", model)
    assert store.spans()[RETRY] == (1, 2)
    assert f"{RETRY} {LIMIT}" in store.spans()


async def test_stopping_early_is_admitted_and_continues_next_time(use, monkeypatch):
    monkeypatch.setattr(module, "BATCH_CHARS", 10)  # one passage per call
    monkeypatch.setattr(module.settings, "STATEMENT_CALLS_PER_RUN", 2)
    store, model = use([RETRY, LIMIT, PROXY]), EchoRouter()

    await update_statements("d1", "u1", model)
    assert "2 of 3" in store.document["statements_note"]
    await update_statements("d1", "u1", model)

    assert model.seen == [[RETRY], [LIMIT], [PROXY]]
    assert store.document["statements_note"] is None


async def test_model_failure_keeps_what_was_found(use, monkeypatch):
    monkeypatch.setattr(module, "BATCH_CHARS", 10)
    store, model = use([RETRY, LIMIT]), EchoRouter(fail_on=1)

    await update_statements("d1", "u1", model)
    assert store.document["statements_status"] == "failed" and len(store.rows) == 1
    assert store.document["statements_followed"] == 1  # known even without the model
    await update_statements("d1", "u1", model)

    assert store.document["statements_status"] == "ready"
    assert model.seen == [[RETRY], [LIMIT]]


async def test_free_tier_limit_is_waited_out(use, monkeypatch):
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(module.asyncio, "sleep", sleep)
    store = use([RETRY])

    class Busy(EchoRouter):
        async def stream_chat(self, messages, **options):
            if len(waits) < self.fail_on:
                raise AllProvidersFailed("429")
            async for chunk in super().stream_chat(messages, **options):
                yield chunk

    model = Busy(fail_on=2)
    await update_statements("d1", "u1", model)
    assert waits == [20, 60] and store.document["statements_status"] == "ready"

    waits.clear()
    store.document["statements_version"] = None
    await update_statements("d1", "u1", Busy(fail_on=99))
    assert store.document["statements_status"] == "failed" and len(waits) == 2


async def test_statement_limit(use, monkeypatch):
    monkeypatch.setattr(module.settings, "MAX_STATEMENTS_PER_DOCUMENT", 1)
    store = use([RETRY, LIMIT])
    await update_statements("d1", "u1", EchoRouter())
    assert len(store.rows) == 1


async def test_version_arriving_while_reading_is_not_missed(use):
    store = use([RETRY], [LIMIT])

    class Slow(EchoRouter):
        async def stream_chat(self, messages, **options):
            store.document["current_version"] = 2
            async for chunk in super().stream_chat(messages, **options):
                yield chunk

    await update_statements("d1", "u1", Slow())
    assert store.spans() == {RETRY: (1, 1), LIMIT: (2, 2)}


async def test_old_document_without_saved_text_says_so(use):
    store = use()
    await update_statements("d1", "u1", EchoRouter())
    assert "not saved" in store.document["statements_note"]
