"""The results again, from the saved replies, without any keys or settings:

    uv run python -m evals.drift.results exam       # --help lists the others

The other commands need the settings of the app, and some of those files are locked. So this
one fills in made-up settings before it starts them. Nothing is sent anywhere."""

import argparse
import importlib
import os
import sys

MADE_UP = {
    "SUPABASE_URL": "http://localhost",
    "SUPABASE_SERVICE_ROLE_KEY": "not-needed",
    "GROQ_API_KEY": "not-needed",
    "GEMINI_API_KEY": "not-needed",
}


# name: (command, what it is asked for)
RESULTS = {
    "practice": ("study", ["--group", "practice"]),
    "exam": ("study", ["--group", "exam"]),
    "second": ("second_study", []),
    "corrections": ("paragraphs", []),
    "doubted-corrections": ("refused", []),
    "code-examples": ("code_examples", []),
    "size-of-a-study": ("power", []),
    "still-wrong-today": ("today", []),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result", choices=RESULTS)
    command, words = RESULTS[parser.parse_args().result]
    os.environ.update(MADE_UP)
    sys.argv = [sys.argv[0], *words]
    # Only now, because importing it reads the settings.
    importlib.import_module(f"evals.drift.{command}").main()


if __name__ == "__main__":
    main()
