import base64
import json

import httpx
import pytest
from postgrest.exceptions import APIError

from app import setup

REF = "abcdefghijklmnopqrst"
ADDRESS = f"https://{REF}.supabase.co"
SECRET_KEY = "sb_secret_" + "a" * 31
PUBLIC_KEY = "sb_publishable_" + "a" * 31


def old_key(role: str) -> str:
    body = base64.urlsafe_b64encode(json.dumps({"role": role}).encode()).decode()
    return f"head.{body.rstrip('=')}.sign"


@pytest.fixture
def world(monkeypatch, tmp_path):
    api, web, docker = tmp_path / "api/.env", tmp_path / "web/.env.local", tmp_path
    for folder, text in (
        (api.parent, "# note\nSUPABASE_URL=https://YOUR-PROJECT.supabase.co\nX=1\n"),
        (web.parent, "NEXT_PUBLIC_API_URL=http://localhost:8000\n"),
        (docker, "NEXT_PUBLIC_SUPABASE_ANON_KEY=\n"),
    ):
        folder.mkdir(exist_ok=True)
        (folder / ".env.example").write_text(text, encoding="utf-8")
    monkeypatch.setattr(setup, "API_ENV", api)
    monkeypatch.setattr(setup, "WEB_ENVS", (web, docker / ".env"))
    monkeypatch.setattr(setup, "SETUP_SQL", tmp_path / "setup.sql")

    class World:
        typed: dict = {
            "SUPABASE_URL": f"https://supabase.com/dashboard/project/{REF}/sql/new",
            "SUPABASE_SERVICE_ROLE_KEY": SECRET_KEY,
            "NEXT_PUBLIC_SUPABASE_ANON_KEY": PUBLIC_KEY,
            "GROQ_API_KEY": "gsk_abc",
            "GEMINI_API_KEY": "AIza-abc",
        }
        codes: dict = {}  # address part -> status
        alg = "ES256"
        table_error: str | None = None
        seen: list = []

    w = World()
    w.api, w.web, w.docker, w.sql = api, web, docker / ".env", tmp_path / "setup.sql"
    w.seen, w.codes, w.typed = [], {}, dict(World.typed)

    def getpass(_prompt):
        shown = w.shown[-1]
        name = next(n for n, q in setup.QUESTIONS.items() if q == shown)
        return w.typed.pop(name, "")  # asked again: only Enter

    def show(*parts):
        if parts[0] in setup.QUESTIONS.values():
            w.shown.append(parts[0])
        print(*parts)

    w.shown = []
    monkeypatch.setattr(setup, "print", show, raising=False)

    def get(url, headers, timeout):
        w.seen.append((url, headers))
        status = next((s for part, s in w.codes.items() if part in url), 200)
        body = {"keys": [{"alg": w.alg}], "mailer_autoconfirm": False}
        return httpx.Response(status, json=body)

    class Client:
        def __getattr__(self, _name):
            return lambda *_: self

        def execute(self):
            if w.table_error:
                raise APIError({"code": w.table_error, "message": "x"})

    monkeypatch.setattr(setup.getpass, "getpass", getpass)
    monkeypatch.setattr(setup.httpx, "get", get)
    monkeypatch.setattr(setup, "create_client", lambda *_: Client())
    monkeypatch.setattr(setup, "somebody_there", lambda: True)
    return w


def test_from_nothing_to_ready(world, capsys):
    typed = dict(world.typed)
    assert setup.main() == 0
    out = capsys.readouterr().out
    assert "Everything is ready" in out and "click the link in an email" in out
    api = world.api.read_text(encoding="utf-8")
    assert api.startswith(f"# note\nSUPABASE_URL={ADDRESS}\nX=1\n")
    assert f"SUPABASE_SERVICE_ROLE_KEY={SECRET_KEY}\n" in api
    for file in (world.web, world.docker):
        text = file.read_text(encoding="utf-8")
        assert f"NEXT_PUBLIC_SUPABASE_URL={ADDRESS}\n" in text
        assert text.count(f"NEXT_PUBLIC_SUPABASE_ANON_KEY={PUBLIC_KEY}\n") == 1
        assert "secret" not in text  # it would end up in the browser
    assert not any(v in out for k, v in typed.items() if k != "SUPABASE_URL")


def test_the_second_run_asks_nothing_and_changes_nothing(world, monkeypatch):
    setup.main()
    before = [f.read_bytes() for f in (world.api, world.web, world.docker)]
    monkeypatch.setattr(setup.getpass, "getpass", None)
    assert setup.main() == 0
    assert before == [f.read_bytes() for f in (world.api, world.web, world.docker)]


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("SUPABASE_SERVICE_ROLE_KEY", PUBLIC_KEY),
        ("SUPABASE_SERVICE_ROLE_KEY", old_key("anon")),
        ("NEXT_PUBLIC_SUPABASE_ANON_KEY", SECRET_KEY),
        ("NEXT_PUBLIC_SUPABASE_ANON_KEY", old_key("service_role")),
        ("SUPABASE_SERVICE_ROLE_KEY", "sb_secret_k-abc"),  # what the page shows
        ("SUPABASE_SERVICE_ROLE_KEY", "sb_secret_k-abc" + "\u2022" * 16),
        ("GROQ_API_KEY", "two words"),
        ("GROQ_API_KEY", ""),
    ],
)
def test_a_wrong_or_swapped_value_is_not_saved(world, capsys, name, text):
    world.typed[name] = text
    assert setup.main() == 1
    assert f"[missing] {name}" in capsys.readouterr().out
    for file in (world.api, world.web, world.docker):
        assert not text or f"{name}={text}" not in file.read_text("utf-8")


def test_without_a_terminal_it_does_not_wait(world, capsys, monkeypatch):
    monkeypatch.setattr(setup, "somebody_there", lambda: False)
    monkeypatch.setattr(setup.getpass, "getpass", None)
    assert setup.main() == 1
    out = capsys.readouterr().out
    assert out.count("[missing]") == 5 and "normal terminal" in out


def test_older_supabase_keys_work_too(world):
    world.typed["SUPABASE_SERVICE_ROLE_KEY"] = old_key("service_role")
    world.typed["NEXT_PUBLIC_SUPABASE_ANON_KEY"] = old_key("anon")
    assert setup.main() == 0


@pytest.mark.parametrize("code", ["PGRST205", "42501"])
def test_missing_tables_give_one_script_to_paste(world, capsys, code):
    world.table_error = code
    assert setup.main() == 1
    assert f"/project/{REF}/sql/new" in capsys.readouterr().out
    sql = world.sql.read_text(encoding="utf-8")
    files = sorted(setup.MIGRATIONS.glob("*.sql"))
    places = [sql.index(f.read_text(encoding="utf-8")) for f in files]
    assert places == sorted(places) and len(places) >= 13


@pytest.mark.parametrize(
    ("part", "said"),
    [
        ("jwks", "paused"),
        ("auth/v1/settings", "publishable key"),
        ("groq", "Groq refuses"),
        ("googleapis", "Gemini key"),
    ],
)
def test_each_refused_value_is_named(world, capsys, part, said):
    world.codes[part] = 401
    assert setup.main() == 1
    assert said in capsys.readouterr().out


def test_a_refused_value_is_asked_for_again(world, capsys, monkeypatch):
    setup.main()
    world.codes["groq"] = 401
    answers = iter(["gsk_wrong", "gsk_right"])

    def getpass(_prompt):
        assert world.shown[-1] == setup.QUESTIONS["GROQ_API_KEY"]
        answer = next(answers)
        if answer == "gsk_right":
            world.codes.clear()
        return answer

    monkeypatch.setattr(setup.getpass, "getpass", getpass)
    assert setup.main() == 0
    assert "GROQ_API_KEY=gsk_right\n" in world.api.read_text(encoding="utf-8")
    assert "Everything is ready" in capsys.readouterr().out


def test_a_key_that_arrives_in_two_lines_is_joined(world, monkeypatch):
    parts = iter([SECRET_KEY[:15], SECRET_KEY[15:]])
    monkeypatch.setattr(setup.getpass, "getpass", lambda _: next(parts))
    assert setup.ask("SUPABASE_SERVICE_ROLE_KEY") == SECRET_KEY


def test_other_problems_are_explained(world, capsys):
    world.alg, world.table_error = "HS256", "PGRST301"
    assert setup.main() == 1
    out = capsys.readouterr().out
    assert "signing keys" in out and "refuses the secret key" in out


def test_a_secret_key_in_the_web_settings_is_found(world, capsys):
    setup.main()
    text = world.web.read_text(encoding="utf-8")
    world.web.write_text(
        text.replace(
            PUBLIC_KEY,
            SECRET_KEY,
        ),
        "utf-8",
    )
    assert setup.main() == 1
    assert "SECRET key" in capsys.readouterr().out


def test_two_different_projects_are_found(world, capsys):
    setup.main()
    other = world.web.read_text(encoding="utf-8").replace(REF, "z" * 20)
    world.web.write_text(other, encoding="utf-8")
    assert setup.main() == 1
    assert "another Supabase project" in capsys.readouterr().out


def test_model_keys_are_checked_without_asking_a_model(world):
    setup.main()
    asked = [url for url, _ in world.seen if "supabase" not in url]
    assert len(asked) == 2 and all(url.endswith("/models") for url in asked)


def test_all_tables_are_known():
    names = setup.tables()
    assert {"documents", "messages", "guide_projects", "traces"} <= set(names)
