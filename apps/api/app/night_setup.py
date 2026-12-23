"""Lets GitHub do the night work, also while your computer is off:

    uv run python -m app.night_setup          # switch it on
    uv run python -m app.night_setup --off    # switch it off and delete the keys there

It copies four keys from apps/api/.env to the encrypted secrets of your repository.
Only their names are printed. Needs the GitHub CLI (gh), signed in as the owner."""

import argparse
import json
import subprocess
from pathlib import Path

from dotenv import dotenv_values

ENV_FILE = Path(__file__).parents[1] / ".env"
KEYS = ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "GROQ_API_KEY", "GEMINI_API_KEY")
SWITCH = "NIGHT_WORK"


def gh(*args: str, text: str | None = None) -> str:
    try:
        done = subprocess.run(
            ["gh", *args],
            input=text,
            capture_output=True,
            encoding="utf-8",
            cwd=ENV_FILE.parent,
        )
    except FileNotFoundError:
        raise SystemExit("The GitHub CLI (gh) is not installed.") from None
    if done.returncode:
        raise SystemExit(f"GitHub said no: {done.stderr.strip()}")
    return done.stdout


def switch_on(repo: str) -> None:
    values = dotenv_values(ENV_FILE)
    if missing := [k for k in KEYS if not values.get(k)]:
        raise SystemExit(f"Missing in {ENV_FILE}: {', '.join(missing)}")
    for key in KEYS:
        # Through stdin: a command line can be seen by other programs.
        gh("secret", "set", key, "--repo", repo, text=values[key])
        print(f"Saved {key}")
    gh("variable", "set", SWITCH, "--repo", repo, "--body", "true")
    print(f"Night work is on for {repo}.")


def switch_off(repo: str) -> None:
    gh("variable", "set", SWITCH, "--repo", repo, "--body", "false")
    there = {s["name"] for s in json.loads(gh("secret", "list", "--repo", repo,
                                              "--json", "name"))}  # fmt: skip
    for key in KEYS:
        if key in there:
            gh("secret", "delete", key, "--repo", repo)
            print(f"Deleted {key}")
    print(f"Night work is off for {repo}.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--off", action="store_true")
    args = parser.parse_args(argv)
    found = json.loads(gh("repo", "view", "--json", "nameWithOwner,isPrivate"))
    if args.off:
        return switch_off(found["nameWithOwner"])
    if not found["isPrivate"]:
        raise SystemExit("This repository is public, so everyone could read the logs.")
    switch_on(found["nameWithOwner"])


if __name__ == "__main__":
    main()
