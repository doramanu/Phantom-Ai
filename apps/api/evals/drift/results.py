"""The results again, from the saved replies, without any keys or settings:

    uv run python -m evals.drift.results exam       # or: practice, second

The commands of the studies need the settings of the app. Those files are locked, so this
one fills in made-up settings before it starts them. Nothing is sent anywhere."""

import argparse
import os
import sys

MADE_UP = {
    "SUPABASE_URL": "http://localhost",
    "SUPABASE_SERVICE_ROLE_KEY": "not-needed",
    "GROQ_API_KEY": "not-needed",
    "GEMINI_API_KEY": "not-needed",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=("practice", "exam", "second"))
    chosen = parser.parse_args().study
    os.environ.update(MADE_UP)
    # Only now, because importing them reads the settings.
    from evals.drift import second_study, study

    sys.argv = [sys.argv[0]]
    if chosen != "second":
        sys.argv += ["--group", chosen]
    (second_study if chosen == "second" else study).main()


if __name__ == "__main__":
    main()
