"""Sets Phantom up, step by step. Run it again until everything is ok:

    uv run python -m app.setup

It asks for the values that are missing, saves them on this computer only, checks each
one, and says what to do next. Checking a model key asks no model, so it uses nothing of
the free limits. Keys are never printed."""

import base64
import getpass
import json
import re
import shutil
import sys
from pathlib import Path

import httpx
from dotenv import dotenv_values
from postgrest.exceptions import APIError
from supabase import create_client

ROOT = Path(__file__).parents[3]
API_ENV = ROOT / "apps/api/.env"
# The same three public values: for `pnpm dev`, and for Docker.
WEB_ENVS = (ROOT / "apps/web/.env.local", ROOT / ".env")
MIGRATIONS = ROOT / "supabase/migrations"
SETUP_SQL = ROOT / "supabase/setup.sql"

URL, SECRET = "SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY"
WEB_URL, WEB_KEY = "NEXT_PUBLIC_SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_ANON_KEY"
QUESTIONS = {
    URL: "Supabase project address (or the link of its dashboard page)",
    SECRET: "Supabase secret key (Project Settings > API Keys, sb_secret_...)",
    WEB_KEY: "Supabase publishable key (same page, sb_publishable_...)",
    "GROQ_API_KEY": "Groq key (console.groq.com/keys)",
    "GEMINI_API_KEY": "Gemini key (aistudio.google.com/apikey)",
}


class Problem(Exception):
    """Says what is wrong and what to do. `name`: the value that is refused."""

    def __init__(self, text: str, name: str | None = None):
        super().__init__(text)
        self.name = name


def read(path: Path) -> dict[str, str]:
    values = dotenv_values(path) if path.exists() else {}
    return {k: v for k, v in values.items() if v and "YOUR-PROJECT" not in v}


def save(path: Path, name: str, value: str) -> None:
    """Changes one line and keeps the others."""
    if not path.exists():
        shutil.copy(path.parent / ".env.example", path)
    lines = path.read_text(encoding="utf-8").splitlines()
    found = [i for i, line in enumerate(lines) if re.match(rf"\s*{name}\s*=", line)]
    # The last one counts when a name is there twice.
    if found:
        lines[found[-1]] = f"{name}={value}"
    else:
        lines.append(f"{name}={value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def project_url(text: str) -> str:
    """From the address of the project, or of any of its dashboard pages."""
    found = re.search(r"dashboard/project/([a-z0-9]{20})\b", text)
    if found or re.fullmatch(r"[a-z0-9]{20}", text):
        return f"https://{found[1] if found else text}.supabase.co"
    return text.rstrip("/")


def role(key: str) -> str:
    """What a Supabase key may do: "secret", "public" or "unknown"."""
    if key.startswith("sb_"):
        return "secret" if key.startswith("sb_secret_") else "public"
    try:  # the older kind says it inside
        body = key.split(".")[1]
        data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        return {"service_role": "secret", "anon": "public"}[data["role"]]
    except (IndexError, KeyError, ValueError, TypeError):
        return "unknown"


def somebody_there() -> bool:
    # Both, because Windows calls an empty input a terminal, and it would wait forever.
    return sys.stdin.isatty() and sys.stdout.isatty()


def wrong(name: str, text: str) -> str | None:
    """Why this cannot be the value."""
    if "\u2022" in text or (text.startswith("sb_") and len(text) < 35):
        return (
            "That is only the part that the page shows. Use the copy button, or click "
            "the eye first and then copy the whole key"
        )
    if not re.fullmatch(r"[\w.:/+=-]+", text):
        return "That does not look right"
    wanted = {SECRET: "secret", WEB_KEY: "public"}.get(name)
    if wanted and role(text) not in (wanted, "unknown"):
        return "That is the other Supabase key"
    return None


def ask(name: str) -> str | None:
    """Asks until the answer can be right. Only Enter leaves it for later."""
    print(QUESTIONS[name])
    before = ""
    while True:
        text = getpass.getpass("  paste it (stays hidden), then Enter: ")
        text = text.strip().strip("\"'")
        if not text:
            return None
        # A key marked on Supabase's page has a line break inside, so it arrives in two.
        if before.startswith("sb_") and not wrong(name, before + text):
            return before + text
        before = text
        if name == URL:
            text = project_url(text)
        if not (reason := wrong(name, text)):
            return text
        print(f"  {reason}. Not saved, please try again.")


def store(name: str, value: str) -> None:
    if name != WEB_KEY:
        save(API_ENV, name, value)
    web = {URL: WEB_URL, WEB_KEY: WEB_KEY}
    if name in web:
        for path in WEB_ENVS:
            save(path, web[name], value)
    print("  Saved.")


def fill_in(can_ask: bool) -> tuple[dict[str, str], list[str]]:
    """Returns all values, and the names that are still missing."""
    values = read(API_ENV)
    if key := next((v for f in WEB_ENVS if (v := read(f).get(WEB_KEY))), None):
        values[WEB_KEY] = key
    for name in QUESTIONS:
        if not values.get(name) and can_ask and (text := ask(name)):
            values[name] = text
            store(name, text)
    for path in WEB_ENVS:
        there = read(path)
        for name, value in ((WEB_URL, values.get(URL)), (WEB_KEY, values.get(WEB_KEY))):
            if value and not there.get(name):
                save(path, name, value)
    return values, [n for n in QUESTIONS if not values.get(n)]


# ---------- the checks ----------


def _get(url: str, **headers) -> httpx.Response:
    try:
        return httpx.get(url, headers=headers, timeout=20)
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise Problem(f"No answer from {httpx.URL(url).host or url}") from exc


def check_web(v: dict) -> None:
    for path in WEB_ENVS:
        there = read(path)
        if role(there.get(WEB_KEY, "")) == "secret":
            raise Problem(f"{path} holds the SECRET key. Everybody could see it there")
        if there.get(WEB_URL, "").rstrip("/") != v[URL].rstrip("/"):
            raise Problem(f"{path} names another Supabase project than the API")


def check_login(v: dict) -> str:
    base = v[URL].rstrip("/")
    keys = _get(f"{base}/auth/v1/.well-known/jwks.json")
    if keys.is_error:
        raise Problem(
            "The project does not answer. Is it paused, or the address wrong?"
        )
    if not any(k.get("alg") == "ES256" for k in keys.json().get("keys", [])):
        raise Problem(
            "Logins are signed the old way. In Supabase, open Project Settings > "
            "JWT Keys, and switch to the new signing keys (ECC P-256)"
        )
    reply = _get(f"{base}/auth/v1/settings", apikey=v[WEB_KEY])
    if reply.is_error:
        raise Problem("Supabase refuses the publishable key", WEB_KEY)
    if reply.json().get("mailer_autoconfirm"):
        return ""
    return "new accounts must click the link in an email first"


def tables() -> list[str]:
    sql = "".join(f.read_text(encoding="utf-8") for f in MIGRATIONS.glob("*.sql"))
    return sorted(set(re.findall(r"create table if not exists public\.(\w+)", sql)))


def write_sql() -> None:
    """All migrations in one file. They can be run again without harm."""
    files = sorted(MIGRATIONS.glob("*.sql"))
    parts = [f"-- {f.name}\n{f.read_text(encoding='utf-8')}" for f in files]
    SETUP_SQL.write_text("\n".join(parts), encoding="utf-8")


def check_database(v: dict) -> str:
    if role(v[SECRET]) == "public":
        raise Problem("This is the publishable key, not the secret one", SECRET)
    client = create_client(v[URL], v[SECRET])
    missing = []
    for table in tables():
        try:
            client.table(table).select("*").limit(1).execute()
        except APIError as exc:
            # not there, or there without access
            if exc.code not in ("PGRST205", "42P01", "42501"):
                raise Problem("Supabase refuses the secret key", SECRET) from None
            missing.append(table)
        except httpx.HTTPError as exc:
            raise Problem("The database does not answer") from exc
    if missing:
        write_sql()
        ref = httpx.URL(v[URL]).host.split(".")[0]
        raise Problem(
            f"{len(missing)} of {len(tables())} tables are not ready. "
            f"Open https://supabase.com/dashboard/project/{ref}/sql/new , paste the "
            f"whole file {SETUP_SQL} , press Run, and confirm. It deletes no data"
        )
    return f"{len(tables())} tables"


def check_groq(v: dict) -> None:
    key = f"Bearer {v['GROQ_API_KEY']}"
    if _get("https://api.groq.com/openai/v1/models", Authorization=key).is_error:
        raise Problem("Groq refuses the key", "GROQ_API_KEY")


def check_gemini(v: dict) -> None:
    url = "https://generativelanguage.googleapis.com/v1beta/models"
    if _get(url, **{"x-goog-api-key": v["GEMINI_API_KEY"]}).is_error:
        raise Problem("Google refuses the Gemini key", "GEMINI_API_KEY")


CHECKS = {
    "Settings of the web app": (check_web, {URL, WEB_KEY}),
    "Login": (check_login, {URL, WEB_KEY}),
    "Database": (check_database, {URL, SECRET}),
    "Groq": (check_groq, {"GROQ_API_KEY"}),
    "Gemini": (check_gemini, {"GEMINI_API_KEY"}),
}


def main() -> int:
    can_ask = somebody_there()
    values, missing = fill_in(can_ask)
    for name in missing:
        print(f"[missing] {name}: {QUESTIONS[name]}")
    if missing and not can_ask:
        print("Start this in a normal terminal, so that it can ask for them.")
    good = not missing
    for title, (check, needs) in CHECKS.items():
        if needs & set(missing):
            continue
        while True:
            try:
                note = check(values)
                print(f"[ok]      {title}" + (f": {note}" if note else ""))
            except Problem as exc:
                print(f"[to do]   {title}: {exc}.")
                # Ask for a refused value again. Only Enter leaves it for later.
                if can_ask and exc.name and (text := ask(exc.name)):
                    values[exc.name] = text
                    store(exc.name, text)
                    continue
                good = False
            break
    if good:
        print("\nEverything is ready. Start the API and the web app (see the README).")
    else:
        print("\nNot ready yet. Do what is said above, then run this again.")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
