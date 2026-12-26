"""Runs the real SQL migrations against a throwaway Postgres 16 + pgvector
(the `pgserver` package -- no Docker, no Supabase needed) with Supabase-style
roles, so the search functions, RLS and permissions are verified for real."""

from pathlib import Path

import pytest

pgserver = pytest.importorskip("pgserver")
psycopg = pytest.importorskip("psycopg")

MIGRATIONS = sorted(
    (Path(__file__).resolve().parents[3] / "supabase" / "migrations").glob("*.sql")
)

USER_A = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
USER_B = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"

# What Supabase provides before any migration runs.
SUPABASE_STUBS = """
create role anon nologin;
create role authenticated nologin;
create role service_role nologin bypassrls;
create schema auth;
create table auth.users (
  id uuid primary key, email text default 'someone@example.com',
  raw_user_meta_data jsonb);
create function auth.uid() returns uuid language sql stable as $$
  select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $$;
create schema extensions;
grant usage on schema public, extensions, auth to anon, authenticated, service_role;
-- Supabase grants everything on new public objects to its API roles by default
-- (this is exactly why the migration must REVOKE the search functions).
alter default privileges in schema public
  grant all on tables to anon, authenticated, service_role;
alter default privileges in schema public
  grant execute on functions to anon, authenticated, service_role;
"""


def vec(i: int) -> str:
    """A 768-dim one-hot vector: vec(0) is most similar to vec(0), not vec(1)."""
    return "[" + ",".join("1" if j == i else "0" for j in range(768)) + "]"


@pytest.fixture(scope="module")
def db_uri(tmp_path_factory):
    server = pgserver.get_server(tmp_path_factory.mktemp("pg"), cleanup_mode="stop")
    uri = server.get_uri()
    with psycopg.connect(uri, autocommit=True) as conn:
        conn.execute(SUPABASE_STUBS)
        conn.execute("alter database postgres set search_path = public, extensions")
    with psycopg.connect(uri, autocommit=True) as conn:  # new session: new path
        for migration in MIGRATIONS:
            conn.execute(migration.read_text(encoding="utf-8"))
        conn.execute("insert into auth.users (id) values (%s), (%s)", (USER_A, USER_B))
    return uri


@pytest.fixture
def conn(db_uri):
    with psycopg.connect(db_uri, autocommit=True) as connection:
        connection.execute("truncate public.documents cascade")
        yield connection


def as_role(conn, role, user_id=None):
    conn.execute(f"set role {role}")
    if user_id:
        conn.execute(
            "select set_config('request.jwt.claim.sub', %s, false)", (user_id,)
        )


def add_doc(conn, user, name, status="ready", chunks=()):
    doc_id = conn.execute(
        "insert into public.documents (user_id, filename, status) values (%s, %s, %s)"
        " returning id",
        (user, name, status),
    ).fetchone()[0]
    for index, (text, i, page) in enumerate(chunks):
        conn.execute(
            "insert into public.document_chunks"
            " (document_id, user_id, chunk_index, page, content, embedding)"
            " values (%s, %s, %s, %s, %s, %s::vector)",
            (doc_id, user, index, page, text, vec(i)),
        )
    return doc_id


def vector_search(conn, user, embedding_index, limit=10, doc_ids=None):
    return conn.execute(
        "select filename, content, page, score from public.match_chunks_vector"
        "(%s::vector, %s::uuid, %s, %s::uuid[])",
        (vec(embedding_index), user, limit, doc_ids),
    ).fetchall()


def keyword_search(conn, user, text, doc_ids=None):
    return conn.execute(
        "select filename, content from public.match_chunks_keyword"
        "(%s, %s::uuid, 10, %s::uuid[])",
        (text, user, doc_ids),
    ).fetchall()


def test_migrations_apply_in_order_and_are_idempotent(db_uri):
    assert len(MIGRATIONS) >= 3
    with psycopg.connect(db_uri, autocommit=True) as connection:
        for migration in MIGRATIONS:  # second run must not fail
            connection.execute(migration.read_text(encoding="utf-8"))


def test_vector_search_ranks_by_similarity(conn):
    add_doc(
        conn, USER_A, "a.pdf", chunks=[("far", 5, 1), ("near", 0, 2), ("mid", 9, 3)]
    )
    as_role(conn, "service_role")

    rows = vector_search(conn, USER_A, embedding_index=0)

    assert [r[1] for r in rows][0] == "near"
    assert rows[0][2] == 2  # page is returned
    assert rows[0][3] == pytest.approx(1.0)  # identical vectors -> similarity 1


def test_vector_search_never_returns_another_users_chunks(conn):
    add_doc(conn, USER_A, "secret.pdf", chunks=[("a-secret", 0, 1)])
    add_doc(conn, USER_B, "mine.pdf", chunks=[("b-note", 1, 1)])
    as_role(conn, "service_role")

    rows = vector_search(conn, USER_B, embedding_index=0)

    assert [r[1] for r in rows] == ["b-note"]  # A's closer chunk is invisible to B
    assert keyword_search(conn, USER_B, "secret") == []


def test_a_user_with_few_chunks_finds_them_among_many_others(conn):
    """An approximate index looks at the nearest rows of everybody first."""
    big = add_doc(conn, USER_A, "big.pdf")
    conn.execute(
        "insert into public.document_chunks"
        " (document_id, user_id, chunk_index, content, embedding)"
        " select %s, %s, n, 'a', %s::vector from generate_series(1, 1500) n",
        (big, USER_A, vec(0)),
    )
    add_doc(conn, USER_B, "small.pdf", chunks=[("b1", 1, 1), ("b2", 2, 1)])
    conn.execute("analyze public.document_chunks")
    # Such an index would be used now, if there was one.
    conn.execute("set enable_seqscan = off; set enable_sort = off")
    as_role(conn, "service_role")

    assert len(vector_search(conn, USER_B, embedding_index=0)) == 2


def test_only_ready_documents_are_searchable(conn):
    add_doc(conn, USER_A, "ready.pdf", "ready", [("visible", 0, 1)])
    add_doc(conn, USER_A, "busy.pdf", "processing", [("hidden-busy", 0, 1)])
    add_doc(conn, USER_A, "bad.pdf", "failed", [("hidden-failed", 0, 1)])
    as_role(conn, "service_role")

    assert [r[1] for r in vector_search(conn, USER_A, 0)] == ["visible"]


def test_document_filter_limits_search_to_chosen_documents(conn):
    doc1 = add_doc(conn, USER_A, "one.pdf", chunks=[("alpha text", 0, 1)])
    add_doc(conn, USER_A, "two.pdf", chunks=[("alpha other", 0, 1)])
    as_role(conn, "service_role")

    rows = vector_search(conn, USER_A, 0, doc_ids=[str(doc1)])

    assert [r[0] for r in rows] == ["one.pdf"]
    assert [r[0] for r in keyword_search(conn, USER_A, "alpha", [str(doc1)])] == [
        "one.pdf"
    ]


def test_keyword_search_stems_words_and_ranks_matches(conn):
    add_doc(
        conn,
        USER_A,
        "hr.pdf",
        chunks=[
            ("Employees accrue annual leave monthly.", 1, 1),
            ("The cafeteria opens at noon.", 2, 1),
        ],
    )
    as_role(conn, "service_role")

    rows = keyword_search(conn, USER_A, "accruing leaves")  # stems to accru/leav

    assert [r[1] for r in rows] == ["Employees accrue annual leave monthly."]


@pytest.mark.parametrize(
    "text", ['"unbalanced quote', "a & | ! ( )", "'; drop table documents; --", ""]
)
def test_keyword_search_survives_hostile_or_odd_input(conn, text):
    add_doc(conn, USER_A, "a.pdf", chunks=[("hello", 0, 1)])
    as_role(conn, "service_role")

    keyword_search(conn, USER_A, text)  # must not raise

    conn.execute("reset role")
    assert conn.execute("select count(*) from public.documents").fetchone()[0] == 1


@pytest.mark.parametrize("role", ["anon", "authenticated"])
def test_browser_roles_cannot_run_the_search_functions(conn, role):
    add_doc(conn, USER_A, "a.pdf", chunks=[("x", 0, 1)])
    as_role(conn, role, USER_B)

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        vector_search(conn, USER_A, 0)  # would otherwise leak A's documents
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        keyword_search(conn, USER_A, "x")


def test_row_level_security_shows_users_only_their_own_rows(conn):
    add_doc(conn, USER_A, "a.pdf", chunks=[("a-chunk", 0, 1)])
    add_doc(conn, USER_B, "b.pdf", chunks=[("b-chunk", 0, 1)])
    conn.execute(
        "insert into public.llm_requests (user_id, provider, model, status)"
        " values (%s, 'groq', 'm', 'ok'), (%s, 'groq', 'm', 'ok')",
        (USER_A, USER_B),
    )
    as_role(conn, "authenticated", USER_A)

    docs = conn.execute("select filename from public.documents").fetchall()
    chunks = conn.execute("select content from public.document_chunks").fetchall()
    usage = conn.execute("select user_id from public.llm_requests").fetchall()

    assert docs == [("a.pdf",)] and chunks == [("a-chunk",)]
    assert [str(r[0]) for r in usage] == [USER_A]


def test_browser_roles_cannot_write_documents_chunks_or_usage(conn):
    as_role(conn, "authenticated", USER_A)

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute(
            "insert into public.documents (user_id, filename) values (%s, 'x')",
            (USER_A,),
        )
    conn.execute("reset role")
    conn.execute("set role authenticated")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute(
            "insert into public.llm_requests (user_id, provider, model, status)"
            " values (%s, 'groq', 'm', 'ok')",
            (USER_A,),
        )


def test_deleting_a_document_removes_its_chunks(conn):
    doc = add_doc(conn, USER_A, "a.pdf", chunks=[("one", 0, 1), ("two", 1, 1)])

    conn.execute("delete from public.documents where id = %s", (doc,))

    assert (
        conn.execute("select count(*) from public.document_chunks").fetchone()[0] == 0
    )


def test_constraints_reject_bad_data(conn):
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(
            "insert into public.documents (user_id, filename, status)"
            " values (%s, 'x', 'banana')",
            (USER_A,),
        )
    doc = add_doc(conn, USER_A, "a.pdf")
    with pytest.raises(psycopg.errors.DataException):  # wrong embedding size
        conn.execute(
            "insert into public.document_chunks"
            " (document_id, user_id, chunk_index, content, embedding)"
            " values (%s, %s, 0, 'x', '[1,2,3]'::vector)",
            (doc, USER_A),
        )
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(
            "insert into public.llm_requests (user_id, provider, model, status)"
            " values (%s, 'groq', 'm', 'weird')",
            (USER_A,),
        )


def test_messages_gets_sources_and_trace_columns(conn):
    columns = {
        r[0]
        for r in conn.execute(
            "select column_name from information_schema.columns"
            " where table_name = 'messages'"
        )
    }
    assert {"sources", "trace"} <= columns


# ---------- Phase 7: long-term memory ----------


def add_memory(conn, user, text, i):
    conn.execute(
        "insert into public.user_memories (user_id, content, embedding)"
        " values (%s, %s, %s::vector)",
        (user, text, vec(i)),
    )


def memory_search(conn, user, embedding_index, limit=5):
    return conn.execute(
        "select content, score from public.match_memories(%s::vector, %s, %s)",
        (vec(embedding_index), user, limit),
    ).fetchall()


@pytest.fixture
def mem(conn):
    conn.execute("truncate public.user_memories, public.memory_settings")
    return conn


def test_memory_search_ranks_by_similarity_and_limits(mem):
    add_memory(mem, USER_A, "likes python", 0)
    add_memory(mem, USER_A, "lives in lisbon", 1)

    rows = memory_search(mem, USER_A, 0)

    assert [r[0] for r in rows] == ["likes python", "lives in lisbon"]
    assert rows[0][1] == pytest.approx(1.0) and rows[1][1] == pytest.approx(0.0)
    assert len(memory_search(mem, USER_A, 0, limit=1)) == 1


def test_memory_search_never_returns_another_users_memories(mem):
    add_memory(mem, USER_A, "a secret", 0)
    add_memory(mem, USER_B, "b secret", 0)

    assert [r[0] for r in memory_search(mem, USER_A, 0)] == ["a secret"]
    assert [r[0] for r in memory_search(mem, USER_B, 0)] == ["b secret"]


@pytest.mark.parametrize("role", ["anon", "authenticated"])
def test_browser_roles_cannot_run_match_memories(mem, role):
    add_memory(mem, USER_A, "a secret", 0)
    as_role(mem, role, USER_B)

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        memory_search(mem, USER_A, 0)  # would otherwise leak A's memories


def test_memory_rls_shows_users_only_their_own_rows(mem):
    add_memory(mem, USER_A, "a fact", 0)
    add_memory(mem, USER_B, "b fact", 1)
    mem.execute(
        "insert into public.memory_settings (user_id, enabled) values (%s, false)",
        (USER_B,),
    )
    as_role(mem, "authenticated", USER_A)

    facts = mem.execute("select content from public.user_memories").fetchall()
    settings = mem.execute("select user_id from public.memory_settings").fetchall()

    assert facts == [("a fact",)]
    assert settings == []  # B's setting is invisible to A


def test_browser_roles_cannot_write_memories_or_settings(mem):
    as_role(mem, "authenticated", USER_A)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        add_memory(mem, USER_A, "forged memory", 0)
    mem.execute("reset role")
    mem.execute("set role authenticated")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        mem.execute(
            "insert into public.memory_settings (user_id, enabled) values (%s, true)",
            (USER_A,),
        )


def test_memory_constraints_and_cascade(mem):
    with pytest.raises(psycopg.errors.CheckViolation):
        add_memory(mem, USER_A, "no", 0)  # shorter than 3 characters
    with pytest.raises(psycopg.errors.CheckViolation):
        add_memory(mem, USER_A, "x" * 301, 0)

    add_memory(mem, USER_A, "a fact", 0)
    mem.execute("delete from auth.users where id = %s", (USER_A,))
    assert mem.execute("select count(*) from public.user_memories").fetchone()[0] == 0
    mem.execute("insert into auth.users (id) values (%s)", (USER_A,))  # restore


def add_trace(conn, user, kind="chat", status="ok"):
    conn.execute(
        "insert into public.traces (id, user_id, kind, status, duration_ms, spans)"
        " values (gen_random_uuid(), %s, %s, %s, 120, '[]'::jsonb)",
        (user, kind, status),
    )


@pytest.fixture
def tr(conn):
    conn.execute("truncate public.traces")
    return conn


def test_trace_rls_shows_users_only_their_own_traces(tr):
    add_trace(tr, USER_A)
    add_trace(tr, USER_B)
    as_role(tr, "authenticated", USER_A)

    rows = tr.execute("select user_id from public.traces").fetchall()

    assert [str(r[0]) for r in rows] == [USER_A]


def test_anon_sees_no_traces(tr):
    add_trace(tr, USER_A)
    as_role(tr, "anon")
    assert tr.execute("select count(*) from public.traces").fetchone()[0] == 0


@pytest.mark.parametrize("statement", ["insert", "update", "delete"])
def test_browser_roles_cannot_write_traces(tr, statement):
    add_trace(tr, USER_A)
    as_role(tr, "authenticated", USER_A)
    sql = {
        "insert": "insert into public.traces (id, user_id, kind, status, duration_ms)"
        f" values (gen_random_uuid(), '{USER_A}', 'chat', 'ok', 1)",
        "update": "update public.traces set status = 'error'",
        "delete": "delete from public.traces",
    }[statement]
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        tr.execute(sql)


def test_trace_constraints_and_cascade(tr):
    with pytest.raises(psycopg.errors.CheckViolation):
        add_trace(tr, USER_A, kind="nonsense")
    with pytest.raises(psycopg.errors.CheckViolation):
        add_trace(tr, USER_A, status="maybe")

    add_trace(tr, USER_A)
    tr.execute("delete from auth.users where id = %s", (USER_A,))
    assert tr.execute("select count(*) from public.traces").fetchone()[0] == 0
    tr.execute("insert into auth.users (id) values (%s)", (USER_A,))  # restore


# ---------- Roadmap step 2: versions and statements ----------


def add_version(conn, doc, user=USER_A, version=1, **fields):
    fields = {"filename": "g.md", "sha256": "x", **fields}
    conn.execute(
        f"insert into public.document_versions (document_id, user_id, version,"
        f" {', '.join(fields)}) values (%s, %s, %s{', %s' * len(fields)})",
        (doc, user, version, *fields.values()),
    )


def add_statement(conn, doc, user=USER_A, text="Retried 3 times.", first=1, last=1):
    conn.execute(
        "insert into public.statements (document_id, user_id, content, cited,"
        " first_version, last_version) values (%s, %s, %s, 'quote', %s, %s)",
        (doc, user, text, first, last),
    )


def test_search_uses_only_the_current_version(conn):
    doc = add_doc(conn, USER_A, "g.md", chunks=[("retry thrice", 0, 1)])
    conn.execute(
        "insert into public.document_chunks"
        " (document_id, user_id, version, chunk_index, content, embedding)"
        " values (%s, %s, 2, 0, 'retry fivefold', %s::vector)",
        (doc, USER_A, vec(0)),
    )

    def found():
        by_meaning = [r[1] for r in vector_search(conn, USER_A, 0)]
        assert by_meaning == [r[1] for r in keyword_search(conn, USER_A, "retry")]
        return by_meaning

    assert found() == ["retry thrice"]  # version 2 is stored but not switched on
    conn.execute("update public.documents set current_version = 2")
    assert found() == ["retry fivefold"]


def test_version_and_statement_rules(conn):
    doc = add_doc(conn, USER_A, "g.md")
    add_version(conn, doc)
    with pytest.raises(psycopg.errors.UniqueViolation):
        add_version(conn, doc)
    with pytest.raises(psycopg.errors.CheckViolation):
        add_version(conn, doc, version=2, label="x" * 61)
    with pytest.raises(psycopg.errors.CheckViolation):
        add_statement(conn, doc, first=2, last=1)

    add_statement(conn, doc)
    conn.execute("delete from public.documents where id = %s", (doc,))
    for table in ("document_versions", "statements"):
        count = conn.execute(f"select count(*) from public.{table}").fetchone()[0]
        assert count == 0


@pytest.mark.parametrize("table", ["document_versions", "statements"])
def test_versions_and_statements_are_private_and_read_only(conn, table):
    for user in (USER_A, USER_B):
        doc = add_doc(conn, user, "g.md")
        add_version(conn, doc, user)
        add_statement(conn, doc, user)
    as_role(conn, "authenticated", USER_A)

    owners = conn.execute(f"select user_id from public.{table}").fetchall()
    assert [str(r[0]) for r in owners] == [USER_A]
    for sql in (f"delete from public.{table}", f"insert into public.{table} default"):
        sql += " values" if "insert" in sql else ""
        if "insert" in sql:
            with pytest.raises(psycopg.errors.Error):
                conn.execute(sql)
        else:
            assert conn.execute(sql).rowcount == 0


# ---------- Roadmap step 3: checks against a change ----------


def add_check(conn, doc, user=USER_A, status="working"):
    return conn.execute(
        "insert into public.guide_checks (document_id, user_id, version, title,"
        " source, change_text, status) values (%s, %s, 1, 'v2', 'text', 'New', %s)"
        " returning id",
        (doc, user, status),
    ).fetchone()[0]


def add_result(conn, check, user=USER_A, verdict="wrong", quote="now 5 times"):
    conn.execute(
        "insert into public.guide_check_results"
        " (check_id, statement_id, user_id, verdict, quote)"
        " select %s, id, %s, %s, %s from public.statements where user_id = %s",
        (check, user, verdict, quote, user),
    )


def test_check_rules(conn):
    doc = add_doc(conn, USER_A, "g.md")
    add_statement(conn, doc)
    check = add_check(conn, doc)
    with pytest.raises(psycopg.errors.UniqueViolation):
        add_check(conn, doc)  # one running check per document
    add_check(conn, doc, status="ready")
    with pytest.raises(psycopg.errors.CheckViolation):
        add_result(conn, check, quote=None)  # no proof, no alarm
    add_result(conn, check)
    with pytest.raises(psycopg.errors.UniqueViolation):
        add_result(conn, check, verdict="true")

    dismissed = conn.execute(
        "update public.guide_check_results set dismissed_at = now()"
        " returning verdict, quote"
    ).fetchone()
    assert dismissed == ("wrong", "now 5 times")  # the alarm itself is kept

    conn.execute("delete from public.documents where id = %s", (doc,))
    for table in ("guide_checks", "guide_check_results"):
        count = conn.execute(f"select count(*) from public.{table}").fetchone()[0]
        assert count == 0


@pytest.mark.parametrize("table", ["guide_checks", "guide_check_results"])
def test_checks_are_private_and_read_only(conn, table):
    for user in (USER_A, USER_B):
        doc = add_doc(conn, user, "g.md")
        add_statement(conn, doc, user)
        add_result(conn, add_check(conn, doc, user), user)
    as_role(conn, "authenticated", USER_A)

    owners = conn.execute(f"select user_id from public.{table}").fetchall()
    assert [str(r[0]) for r in owners] == [USER_A]
    assert conn.execute(f"delete from public.{table}").rowcount == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute(f"insert into public.{table} select * from public.{table} limit 1")


# ---------- Roadmap step 4: which release ----------


def add_run(conn, check, user=USER_A):
    return conn.execute(
        "insert into public.guide_release_runs"
        " (check_id, user_id, package, old_release, new_release)"
        " values (%s, %s, 'httpx', '0.19.0', '0.20.0') returning id",
        (check, user),
    ).fetchone()[0]


def add_test(conn, run, user=USER_A, **fields):
    fields = {"outcome": "still_true", **fields}
    conn.execute(
        "insert into public.guide_release_tests (run_id, statement_id, user_id,"
        f" {', '.join(fields)}) select %s, id, %s{', %s' * len(fields)}"
        " from public.statements where user_id = %s",
        (run, user, *fields.values(), user),
    )


def test_release_run_rules(conn):
    doc = add_doc(conn, USER_A, "g.md")
    add_statement(conn, doc)
    check = add_check(conn, doc)
    run = add_run(conn, check)
    with pytest.raises(psycopg.errors.UniqueViolation):
        add_run(conn, check)
    with pytest.raises(psycopg.errors.CheckViolation):
        add_test(conn, run, outcome="changed", last_true="0.19.0")
    with pytest.raises(psycopg.errors.CheckViolation):
        add_test(conn, run, outcome="maybe")
    add_test(conn, run, outcome=None, code="x")
    with pytest.raises(psycopg.errors.UniqueViolation):
        add_test(conn, run)

    conn.execute("delete from public.guide_checks where id = %s", (check,))
    for table in ("guide_release_runs", "guide_release_tests"):
        count = conn.execute(f"select count(*) from public.{table}").fetchone()[0]
        assert count == 0


@pytest.mark.parametrize("table", ["guide_release_runs", "guide_release_tests"])
def test_release_runs_are_private_and_read_only(conn, table):
    for user in (USER_A, USER_B):
        doc = add_doc(conn, user, "g.md")
        add_statement(conn, doc, user)
        add_test(conn, add_run(conn, add_check(conn, doc, user), user), user)
    as_role(conn, "authenticated", USER_A)

    owners = conn.execute(f"select user_id from public.{table}").fetchall()
    assert [str(r[0]) for r in owners] == [USER_A]
    assert conn.execute(f"delete from public.{table}").rowcount == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute(f"insert into public.{table} select * from public.{table} limit 1")


# ---------- Roadmap step 5: fixes ----------


def add_fix(conn, check, user=USER_A, **fields):
    fields = {"old_text": "old", "status": "writing", **fields}
    conn.execute(
        "insert into public.guide_fixes (check_id, statement_id, user_id,"
        f" {', '.join(fields)}) select %s, id, %s{', %s' * len(fields)}"
        " from public.statements where user_id = %s",
        (check, user, *fields.values(), user),
    )


def test_fix_rules_and_privacy(conn):
    checks = {}
    for user in (USER_A, USER_B):
        doc = add_doc(conn, user, "g.md")
        add_statement(conn, doc, user)
        checks[user] = add_check(conn, doc, user)
    check = checks[USER_A]
    with pytest.raises(psycopg.errors.CheckViolation):
        add_fix(conn, check, status="ready")  # nothing to approve
    with pytest.raises(psycopg.errors.CheckViolation):
        add_fix(conn, check, status="opened", new_text="n")  # no address
    add_fix(conn, check)
    with pytest.raises(psycopg.errors.UniqueViolation):
        add_fix(conn, check)
    add_fix(conn, checks[USER_B], USER_B)
    as_role(conn, "authenticated", USER_A)
    owners = conn.execute("select user_id from public.guide_fixes").fetchall()
    assert [str(r[0]) for r in owners] == [USER_A]
    assert conn.execute("update public.guide_fixes set status = 'ready'").rowcount == 0


# ---------- Roadmap step 6: night work ----------


def add_night_job(conn, doc, user=USER_A, **fields):
    fields = {"new_release": "0.20.0", **fields}
    return conn.execute(
        "insert into public.night_jobs"
        " (document_id, user_id, package, old_release, change_text,"
        f" {', '.join(fields)}) values (%s, %s, 'httpx', '0.19.0', 'x'"
        f"{', %s' * len(fields)}) returning id",
        (doc, user, *fields.values()),
    ).fetchone()[0]


def test_a_release_is_only_once_on_the_list(conn):
    doc = add_doc(conn, USER_A, "g.md")
    add_night_job(conn, doc)
    with pytest.raises(psycopg.errors.UniqueViolation):
        add_night_job(conn, doc)
    add_night_job(conn, doc, new_release="0.21.0")
    for bad in ({"status": "working"}, {"status": "done"}, {"stage": "done"}):
        with pytest.raises(psycopg.errors.CheckViolation):
            add_night_job(conn, doc, new_release="9", **bad)


def test_night_work_is_private_and_read_only(conn):
    for user in (USER_A, USER_B):
        doc = add_doc(conn, user, "g.md")
        add_night_job(conn, doc, user)
        conn.execute(
            "insert into public.guide_watches"
            " (document_id, user_id, package, last_release)"
            " values (%s, %s, 'httpx', '0.19.0')",
            (doc, user),
        )
    as_role(conn, "authenticated", USER_A)
    for table in ("night_jobs", "guide_watches"):
        rows = conn.execute(f"select user_id from public.{table}").fetchall()
        assert [str(r[0]) for r in rows] == [USER_A]
        changed = conn.execute(f"update public.{table} set package = 'x'")
        assert changed.rowcount == 0


# ---------- The first tables: a new project is set up from the files alone ----------


def test_signing_up_creates_the_profile(conn):
    user = "cccccccc-cccc-cccc-cccc-cccccccccccc"
    conn.execute(
        "insert into auth.users (id, email, raw_user_meta_data)"
        " values (%s, 'c@example.com', '{\"full_name\": \"Cee\"}')",
        (user,),
    )
    find = "select email, full_name from public.profiles where id = %s"
    assert conn.execute(find, (user,)).fetchone() == ("c@example.com", "Cee")
    conn.execute("delete from auth.users where id = %s", (user,))
    assert conn.execute(find, (user,)).fetchone() is None


def add_message(conn, conversation, role="user"):
    conn.execute(
        "insert into public.messages (conversation_id, role, content)"
        " values (%s, %s, 'hi')",
        (conversation, role),
    )


def test_chats_are_private_and_deleted_as_a_whole(conn):
    chats = {
        user: conn.execute(
            "insert into public.conversations (user_id) values (%s) returning id",
            (user,),
        ).fetchone()[0]
        for user in (USER_A, USER_B)
    }
    for chat in chats.values():
        add_message(conn, chat)
    with pytest.raises(psycopg.errors.CheckViolation):
        add_message(conn, chats[USER_A], role="system")

    as_role(conn, "authenticated", USER_A)
    seen = conn.execute("select id, title from public.conversations").fetchall()
    assert seen == [(chats[USER_A], "New Chat")]
    seen = conn.execute("select conversation_id from public.messages").fetchall()
    assert seen == [(chats[USER_A],)]
    profiles = conn.execute("select id from public.profiles").fetchall()
    assert [str(row[0]) for row in profiles] == [USER_A]
    add_message(conn, chats[USER_A])
    for refused in (
        lambda: add_message(conn, chats[USER_B]),
        lambda: conn.execute(
            "insert into public.conversations (user_id) values (%s)", (USER_B,)
        ),
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            refused()

    conn.execute("reset role")
    conn.execute("delete from public.conversations")
    assert conn.execute("select count(*) from public.messages").fetchone() == (0,)


# ---------- followed GitHub projects ----------


def add_project(conn, user, repo="me/repo", **more):
    fields = {"user_id": user, "repo": repo} | more
    names = ", ".join(fields)
    marks = ", ".join(["%s"] * len(fields))
    query = f"insert into public.guide_projects ({names}) values ({marks}) returning id"
    return conn.execute(query, list(fields.values())).fetchone()[0]


def test_deleting_a_project_keeps_its_documents(conn):
    doc = add_doc(conn, USER_A, "README.md")
    project = add_project(conn, USER_A)
    link = (
        "insert into public.project_guides (document_id, project_id, user_id, path)"
        " values (%s, %s, %s, 'README.md')"
    )
    conn.execute(link, (doc, project, USER_A))
    as_role(conn, "authenticated", USER_B)
    for table in ("guide_projects", "project_guides"):
        assert conn.execute(f"select * from public.{table}").fetchall() == []
    conn.execute("reset role")
    conn.execute("delete from public.guide_projects where id = %s", (project,))
    left = conn.execute("select count(*) from public.project_guides").fetchone()
    kept = conn.execute("select id from public.documents where id = %s", (doc,))
    assert left == (0,) and kept.fetchone() == (doc,)


@pytest.mark.parametrize(
    "bad", [{"repo": "no-slash"}, {"repo": "a/b c"}, {"package": "httpx"}]
)
def test_bad_projects_are_refused(conn, bad):
    with pytest.raises(psycopg.errors.CheckViolation):
        add_project(conn, USER_A, **bad)


# ---------- projects made after May 2026: new tables are closed for all ----------


def test_a_new_supabase_project_lets_only_the_api_in(db_uri):
    with psycopg.connect(db_uri, autocommit=True) as conn:
        conn.execute("create database fresh")
    stubs = SUPABASE_STUBS.split("alter default privileges")[0]
    stubs = "\n".join(s for s in stubs.splitlines() if not s.startswith("create role"))
    with psycopg.connect(db_uri, dbname="fresh", autocommit=True) as conn:
        conn.execute(stubs)
        conn.execute("alter database fresh set search_path = public, extensions")
        conn.execute("alter default privileges revoke execute on functions from public")
    with psycopg.connect(db_uri, dbname="fresh", autocommit=True) as conn:
        for migration in MIGRATIONS:
            conn.execute(migration.read_text(encoding="utf-8"))
        conn.execute("create table public.added_later (id int)")
        may = """select c.relname from pg_class c, unnest(array[
            'select', 'insert', 'update', 'delete']) as p
            where c.relnamespace = 'public'::regnamespace and c.relkind = 'r'
            and has_table_privilege(%s, c.oid, p) group by 1 having count(*) = %s"""
        tables = conn.execute(
            "select tablename from pg_tables where schemaname = 'public'"
        ).fetchall()
        assert len(tables) > 15
        assert set(conn.execute(may, ("service_role", 4))) == set(tables)
        for role in ("anon", "authenticated"):
            for how_many in (1, 2, 3, 4):
                assert conn.execute(may, (role, how_many)).fetchall() == []
        search = """select has_function_privilege('service_role', oid, 'execute')
            from pg_proc where proname like 'match\\_%'"""
        assert set(conn.execute(search)) == {(True,)}
