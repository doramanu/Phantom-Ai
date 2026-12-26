import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from mcp import Client

from app import mcp_server
from app.services.guides import problems, read_back
from app.services.rag.embeddings import EmbeddingError
from app.services.rag.retrieval import Hit

ME = "11111111-1111-1111-1111-111111111111"
CHECK = "httpx 0.19.0 to 0.20.0"
OLD = "It follows redirects."


def result(statement="s1", verdict="wrong", cited=OLD, document="d1", **more) -> dict:
    return {
        "check_id": "c1",
        "statement_id": statement,
        "verdict": verdict,
        "quote": "Redirects are off by default.",
        "reason": "The default changed.",
        "statements": {
            "content": f"HTTPX: {cited}",
            "cited": cited,
            "page": None,
            "last_version": 1,
        },
        "guide_checks": {
            "document_id": document,
            "title": CHECK,
            "documents": {
                "filename": "docs/guide.md",
                "current_version": 1,
                "statements_followed": 1,
            },
        },
    } | more


def proof(statement: str, outcome: str, check="c1") -> dict:
    return {
        "statement_id": statement,
        "outcome": outcome,
        "last_true": "0.19.0",
        "first_wrong": "0.20.0",
        "guide_release_runs": {"check_id": check},
    }


def fixed(**more) -> dict:
    return {
        "check_id": "c1",
        "statement_id": "s1",
        "status": "ready",
        "old_text": OLD,
        "new_text": "It does not follow redirects.",
        "note": None,
        "test_outcome": "passed",
        "pr_url": None,
    } | more


@pytest.fixture
def rows(monkeypatch):
    """The saved rows of this user. Asking for another user fails."""
    saved = {
        "guide_check_results": [result()],
        "guide_release_tests": [proof("s1", "changed")],
        "guide_fixes": [fixed()],
        "guide_checks": [
            {
                "document_id": "d1",
                "title": CHECK,
                "status": "ready",
                "created_at": "2026-12-23T10:00:00+00:00",
            }
        ],
        "guide_watches": [{"document_id": "d1", "package": "httpx"}],
        "documents": [
            {"id": "d1", "filename": "docs/guide.md"},
            {"id": "d2", "filename": "docs/other.md"},
        ],
    }

    def own(table, _fields, user_id, unlike=None):
        assert user_id == ME
        # Without this, true verdicts would fill the pages.
        assert (unlike == ("verdict", "true")) == (table == "guide_check_results")
        return saved[table]

    def documents(user_id):
        assert user_id == ME
        return saved["documents"]

    monkeypatch.setattr(problems, "_own", own)
    monkeypatch.setattr(problems.documents, "list_documents", documents)
    return saved


@pytest.fixture
def search(monkeypatch):
    found = MagicMock()
    found.hits = [
        Hit("h1", "d1", "docs/guide.md", 0, None, "Hello.\nIt follows\nredirects."),
        Hit("h2", "d2", "docs/other.md", 0, 3, "Something else."),
    ]

    async def retrieve(user_id, query, embedder, top_k, document_ids):
        found(user_id, query, document_ids)
        if isinstance(found.hits, Exception):
            raise found.hits
        return found.hits

    monkeypatch.setattr(mcp_server, "retrieve", retrieve)
    return found


def with_client(use):
    async def go():
        async with Client(mcp_server.build_server(ME, None)) as client:
            return await use(client)

    return asyncio.run(go())


def ask(name: str, **args):
    answer = with_client(lambda client: client.call_tool(name, args))
    text = answer.content[0].text
    return text if answer.is_error else json.loads(text)


# ---------- the known problems ----------


def test_an_outdated_sentence_comes_with_its_proof(rows):
    (one,) = [problems.explain(p) for p in problems.open_problems(ME)]

    assert one["sentence"] == OLD and one["judgement"] == "wrong"
    assert one["checked_against"] == CHECK
    assert one["test"].endswith("right in 0.19.0, wrong since 0.20.0.")
    assert one["corrected_text"]["text"] == "It does not follow redirects."
    assert "not approved" in one["corrected_text"]["state"]
    assert one["link"].endswith("/documents/d1")


def test_a_sentence_that_was_changed_since_is_left_out(rows):
    document = rows["guide_check_results"][0]["guide_checks"]["documents"]
    document |= {"current_version": 2, "statements_followed": 2}
    assert problems.open_problems(ME) == []


def test_a_dismissed_alarm_is_left_out(rows):
    rows["guide_check_results"][0]["dismissed_at"] = "2026-12-26"
    assert problems.open_problems(ME) == []


def test_only_decided_alarms_count_for_how_often_phantom_was_right(rows):
    count = lambda: problems.track_record(ME)  # noqa: E731
    assert count() == {"right": 0, "false": 0}  # a correction nobody approved yet
    rows["guide_check_results"].append(result("s2", dismissed_at="2026-12-26"))
    rows["guide_fixes"][0]["status"] = "opened"
    assert count() == {"right": 1, "false": 1}
    rows["guide_fixes"][0]["note"] = read_back.CLOSED  # without merging
    assert count() == {"right": 0, "false": 1}
    rows["guide_fixes"][0]["note"] = read_back.MERGED
    rows["guide_check_results"][0]["dismissed_at"] = "2026-12-26"  # the last word
    assert count() == {"right": 0, "false": 2}


def test_a_version_that_was_not_compared_yet_hides_nothing(rows):
    document = rows["guide_check_results"][0]["guide_checks"]["documents"]
    document |= {"current_version": 2, "statements_followed": 1}
    assert len(problems.open_problems(ME)) == 1


def test_the_surest_is_first_and_a_sentence_is_listed_once(rows):
    rows["guide_check_results"] = [
        result("maybe", "unsure"),
        result("false", "wrong"),
        result("wrong", "wrong"),
        result("sure", "unsure", check_id="c2"),
        result("sure", "unsure"),
    ]
    rows["guide_release_tests"] = [
        proof("false", "still_true"),
        proof("sure", "changed"),
    ]
    found = problems.open_problems(ME)

    assert [p["statement_id"] for p in found] == ["sure", "wrong", "maybe", "false"]
    assert found[0]["check_id"] == "c1"  # the check whose test proved it
    assert "false alarm" in problems.explain(found[-1])["test"]


@pytest.mark.parametrize("status", ["writing", "failed", "rejected"])
def test_only_a_usable_correction_is_given(rows, status):
    rows["guide_fixes"] = [fixed(status=status)]
    (one,) = problems.open_problems(ME)
    assert problems.explain(one)["corrected_text"] is None


# ---------- the home page ----------


@pytest.fixture
def jobs(rows):
    return rows.setdefault("night_jobs", [])


def job(**more) -> dict:
    return {
        "id": "j",
        "document_id": "d1",
        "check_id": "c1",
        "package": "httpx",
        "new_release": "0.20.0",
        "note": None,
        "status": "done",
        "read_at": None,
        "documents": {"filename": "docs/guide.md"},
    } | more


def test_the_home_page_shows_what_needs_you(rows, jobs):
    jobs += [job(), job(status="working"), job(status="failed", note="Stopped")]
    rows["guide_watches"][0]["looked_at"] = "2026-12-24T01:00:00+00:00"
    home = problems.overview(ME)

    (card,) = home["problems"]
    assert (home["count"], home["wrong"], home["working"]) == (1, 1, 1)
    assert card["check_id"] == "c1"  # its link opens this check, not the newest one
    assert card["sentence"] == OLD and card["test"]["first_wrong"] == "0.20.0"
    assert {"op": "removed", "text": "follows "} in card["words"]
    assert home["stopped"][0]["note"] == "Stopped"
    assert home["looked_at"].startswith("2026-12-24") and len(home["guides"]) == 2


def test_what_was_read_or_waits_for_review_is_not_asked_again(rows, jobs):
    rows["guide_watches"][0]["looked_at"] = None
    jobs += [job(check_id=f"new{n}") for n in range(60)]
    jobs.append(job(read_at="2026-12-24"))  # an old one
    assert problems.overview(ME)["count"] == 0
    jobs.clear()
    rows["guide_fixes"] = [fixed(status="opened", pr_url="https://github.com/a/b/1")]
    home = problems.overview(ME)
    assert home["count"] == 0 and home["looked_at"] is None
    assert home["in_review"] == [
        {
            "guide": "docs/guide.md",
            "url": "https://github.com/a/b/1",
            "trouble": None,
        }
    ]


def test_a_closed_pull_request_is_a_problem_again_and_a_merged_one_is_not(rows, jobs):
    rows["guide_watches"][0]["looked_at"] = None
    for note, count in ((read_back.CLOSED, 1), (read_back.MERGED, 0)):
        rows["guide_fixes"] = [fixed(status="opened", pr_url="u", note=note)]
        home = problems.overview(ME)
        assert (home["count"], home["in_review"]) == (count, [])


def test_the_home_page_needs_a_login(anon_client):
    assert anon_client.get("/api/home").status_code in (401, 403)


# ---------- what another tool can ask ----------


def test_the_other_tool_can_only_read(rows):
    listed = with_client(lambda client: client.list_tools()).tools

    assert {t.name for t in listed} == {"list_guides", "list_problems", "search_guides"}
    assert all(t.annotations.read_only_hint for t in listed)


def test_guides_say_whether_they_were_checked(rows):
    first, second = ask("list_guides")["guides"]

    assert first["open_problems"] == 1 and first["watched_package"] == "httpx"
    assert first["last_check"] == {"against": CHECK, "on": "2026-12-23"}
    assert second["open_problems"] == 0 and second["last_check"] is None


def test_problems_of_one_guide(rows):
    assert ask("list_problems")["count"] == 1
    assert ask("list_problems", guide="guide.md")["count"] == 1
    assert ask("list_problems", guide="d2") == {"count": 0, "problems": []}


def test_a_name_must_fit_exactly_one_guide(rows):
    assert "docs/guide.md, docs/other.md" in ask("list_problems", guide="missing.md")
    both = ask("list_problems", guide="docs")
    assert "More than one" in both and "d1" in both and "d2" in both


def test_a_search_marks_outdated_sentences(rows, search):
    rows["guide_check_results"].append(result("s3", "wrong", "Somewhere else."))
    first, second = ask("search_guides", query=" redirects ")["passages"]

    search.assert_called_once_with(ME, "redirects", None)
    assert [p["sentence"] for p in first["outdated"]] == [OLD]  # over a line break
    assert first["problems_elsewhere_in_this_guide"] == 1
    assert second["outdated"] == [] and second["last_check"] is None
    assert second["page"] == 3


def test_a_search_in_one_guide(rows, search):
    ask("search_guides", query="x", guide="other.md")
    search.assert_called_once_with(ME, "x", ["d2"])


@pytest.mark.parametrize("query", ["", "  ", "x" * 501])
def test_a_bad_query_is_refused(rows, search, query):
    assert "characters" in ask("search_guides", query=query)
    search.assert_not_called()


@pytest.mark.parametrize("error", [EmbeddingError("key abc"), ValueError("key abc")])
def test_a_failed_search_gives_no_details(rows, search, error):
    search.hits = error
    text = ask("search_guides", query="x")
    assert "Try again" in text and "abc" not in text


def test_a_database_error_gives_no_details(rows, monkeypatch):
    monkeypatch.setattr(problems, "list_guides", MagicMock(side_effect=OSError("abc")))
    text = ask("list_guides")
    assert "Try again" in text and "abc" not in text


# ---------- starting it ----------


def accounts(monkeypatch, rows: list[dict]) -> MagicMock:
    database = MagicMock()
    query = database.table.return_value.select.return_value.eq
    query.return_value.execute.return_value.data = rows
    monkeypatch.setattr(mcp_server, "supabase_admin", database)
    return query


def test_the_settings_for_the_other_tool_hold_no_key(monkeypatch, capsys):
    query = accounts(monkeypatch, [{"id": ME}])
    mcp_server.main(["--user", " Me@Example.com ", "--config"])

    query.assert_called_once_with("email", "me@example.com")
    text = capsys.readouterr().out
    server = json.loads(text)["mcpServers"]["phantom"]
    assert server["args"][-2:] == ["--user", "me@example.com"]
    folder = Path(server["args"][server["args"].index("--directory") + 1])
    assert (folder / "app" / "mcp_server.py").exists()
    assert mcp_server.settings.SUPABASE_SERVICE_ROLE_KEY not in text


@pytest.mark.parametrize(
    ("email", "message"), [("", "--user"), ("a@b.c", "no account")]
)
def test_without_a_known_account_it_does_not_start(monkeypatch, email, message):
    accounts(monkeypatch, [])
    with pytest.raises(SystemExit, match=message):
        mcp_server.main(["--user", email])


def test_nothing_but_the_protocol_is_printed():
    """A stray print would break the connection, so a real process is started."""
    code = (
        "from app import mcp_server as m; m.find_user = lambda e: 'x';"
        "m.get_embedder = lambda: None; m.main(['--user', 'a@b.c'])"
    )
    hello = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    }
    done = subprocess.run(
        [sys.executable, "-c", code],
        input=json.dumps(hello) + "\n",
        capture_output=True,
        text=True,
        timeout=60,
        cwd=Path(mcp_server.__file__).parents[1],
        env=os.environ,
    )
    lines = done.stdout.splitlines()
    assert lines, done.stderr
    assert all(json.loads(line)["jsonrpc"] == "2.0" for line in lines)
    assert "Phantom" in json.loads(lines[0])["result"]["instructions"]


def test_all_rows_are_read_not_only_the_first_thousand(monkeypatch):
    rows, query = [{"n": n} for n in range(2500)], MagicMock()
    for name in ("select", "eq", "neq", "order"):
        getattr(query, name).return_value = query
    query.range = lambda first, last: MagicMock(
        execute=lambda: MagicMock(data=rows[first : last + 1])
    )
    monkeypatch.setattr(problems, "_table", lambda _name: query)
    assert problems._own("t", "statement_id", ME, ("verdict", "true")) == rows
    query.neq.assert_called_with("verdict", "true")
    query.eq.assert_called_with("user_id", ME)
