# Drift cases

Each JSON file is one real change in a public project, plus statements that were true
before it. Running the old and the new version decides whether each one is still true.

```bash
cd apps/api
uv run python -m evals.drift.oracle     # find the answers by running the software
uv run python -m evals.drift            # score the three methods
```

| Field | Meaning |
|---|---|
| `source` | Link to the real change or the fix that revealed it |
| `changes` | What was edited: text before and after |
| `facts[].text` | One statement, in plain words |
| `facts[].cited` | The exact old passage it relied on |
| `facts[].stale` | `true`: now wrong. `false`: still true. `null`: left out |

A model never decides `stale`. [How the answers are found](../../../../../docs/DRIFT_ANSWERS.md).

## Cases and credits

12 changes, 93 statements. In most cases the change is the project's own release note,
and each statement quotes a guide from the version before it. Where a quoted passage was
later edited, that edit is recorded too.

| Files | Project | Versions | Licence |
|---|---|---|---|
| `pydantic-partial-json` | [Pydantic](https://github.com/pydantic/pydantic) | 2.9.2 → 2.10.0 | [MIT](licenses/pydantic.txt) |
| `uv-macos-directories` | [uv](https://github.com/astral-sh/uv) | 0.2.37 → 0.3.0 | [MIT](licenses/uv.txt) |
| `httpx-redirects`, `httpx-default-encoding`, `httpx-netrc-and-logging` | [HTTPX](https://github.com/encode/httpx) | 0.19.0 → 0.24.0 | [BSD-3-Clause](licenses/httpx.txt) |
| `flask-env-deprecated`, `flask-old-settings-removed`, `flask-server-name` | [Flask](https://github.com/pallets/flask) | 2.1.3 → 3.1.0 | [BSD-3-Clause](licenses/flask.txt) |
| `click-flag-defaults`, `click-deprecated-classes` | [Click](https://github.com/pallets/click) | 8.1.8 → 8.3.0 | [BSD-3-Clause](licenses/click.txt) |
| `pytest-warnings-now-errors`, `pytest-collection-order` | [pytest](https://github.com/pytest-dev/pytest) | 7.4.4 → 8.0.0 | [MIT](licenses/pytest.txt) |

Quoted documentation text belongs to its authors and is used under those licences. Using
it does not mean any of these projects reviewed or endorses this work.
