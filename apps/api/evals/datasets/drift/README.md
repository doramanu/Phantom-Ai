# Drift cases

Each JSON file is one real change in a public project, plus statements that were true
before it. Running the old and the new version decides whether each one is still true.

```bash
cd apps/api
uv run python -m evals.drift.oracle     # find the answers by running the software
uv run python -m evals.drift            # score the three methods on the pilot
uv run python -m evals.drift.study      # score all five methods on the practice group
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

| Group | Changes | Now wrong | Still true | Left out | Used for |
|---|---|---|---|---|---|
| Pilot | 12 | 29 | 52 | 12 | First test |
| Practice | 14 | 23 | 80 | 4 | Improving the checker |
| Exam | 24 | 17 | 156 | 3 | The final result, run once |

In most cases the change is the project's own release note, and each statement quotes a
guide from the version before it. Where a quoted passage was later edited, that edit is
recorded too. [Rules of the study](../../../../../docs/STUDY_PLAN.md).

The exam group is locked: the study command refuses it until the finished version of the
checker is written down, and again if the checker changes after that.

### Pilot

| Files | Project | Versions | Licence |
|---|---|---|---|
| `pydantic-partial-json` | [Pydantic](https://github.com/pydantic/pydantic) | 2.9.2 → 2.10.0 | [MIT](licenses/pydantic.txt) |
| `uv-macos-directories` | [uv](https://github.com/astral-sh/uv) | 0.2.37 → 0.3.0 | [MIT](licenses/uv.txt) |
| `httpx-redirects`, `httpx-default-encoding`, `httpx-netrc-and-logging` | [HTTPX](https://github.com/encode/httpx) | 0.19.0 → 0.24.0 | [BSD-3-Clause](licenses/httpx.txt) |
| `flask-env-deprecated`, `flask-old-settings-removed`, `flask-server-name` | [Flask](https://github.com/pallets/flask) | 2.1.3 → 3.1.0 | [BSD-3-Clause](licenses/flask.txt) |
| `click-flag-defaults`, `click-deprecated-classes` | [Click](https://github.com/pallets/click) | 8.1.8 → 8.3.0 | [BSD-3-Clause](licenses/click.txt) |
| `pytest-warnings-now-errors`, `pytest-collection-order` | [pytest](https://github.com/pytest-dev/pytest) | 7.4.4 → 8.0.0 | [MIT](licenses/pytest.txt) |

### Practice

| Files (in `practice/`) | Project | Versions | Licence |
|---|---|---|---|
| `cachetools-deprecated-parts-removed`, `cachetools-expiry-and-keys` | [cachetools](https://github.com/tkem/cachetools) | 7.3.0 → 8.0.0, 4.2.4 → 5.0.0 | [MIT](licenses/cachetools.txt) |
| `cattrs-abstract-sets`, `cattrs-renamed-parameter` | [cattrs](https://github.com/python-attrs/cattrs) | 25.2.0 → 25.3.0, 1.9.0 → 1.10.0 | [MIT](licenses/cattrs.txt) |
| `isort-parallel-default`, `isort-stdlib-list` | [isort](https://github.com/PyCQA/isort) | 5.7.0 → 5.8.0, 5.9.3 → 5.10.0 | [MIT](licenses/isort.txt) |
| `more-itertools-breaking-cleanup`, `more-itertools-stricter-sizes` | [more-itertools](https://github.com/more-itertools/more-itertools) | 10.8.0 → 11.0.0, 11.1.0 → 11.2.0 | [MIT](licenses/more-itertools.txt) |
| `packaging-legacy-versions-removed`, `packaging-prerelease-rules` | [packaging](https://github.com/pypa/packaging) | 21.3 → 22.0, 25.0 → 26.0 | [Apache-2.0 or BSD-2-Clause](licenses/packaging.txt) |
| `structlog-exception-groups`, `structlog-proxy-context` | [structlog](https://github.com/hynek/structlog) | 25.3.0 → 25.4.0, 23.3.0 → 24.1.0 | [MIT or Apache-2.0](licenses/structlog.txt) |
| `urllib3-json-headers-kept`, `urllib3-secure-extra-removed` | [urllib3](https://github.com/urllib3/urllib3) | 2.1.0 → 2.2.0, 2.0.7 → 2.1.0 | [MIT](licenses/urllib3.txt) |

### Exam

| Files (in `exam/`) | Project | Versions | Licence |
|---|---|---|---|
| `aiohttp-client-middleware`, `aiohttp-zstd-compression` | [aiohttp](https://github.com/aio-libs/aiohttp) | 3.11.18 → 3.12.0, 3.12.15 → 3.13.0 | [Apache-2.0](licenses/aiohttp.txt) |
| `attrs-evolve-not-nested`, `attrs-hash-argument-stays` | [attrs](https://github.com/python-attrs/attrs) | 21.1.0 → 21.2.0, 24.1.0 → 24.2.0 | [MIT](licenses/attrs.txt) |
| `black-action-version`, `black-gitignore-rules` | [black](https://github.com/psf/black) | 23.1.0 → 23.3.0, 22.10.0 → 22.12.0 | [MIT](licenses/black.txt) |
| `coverage-html-index-pages`, `coverage-separate-totals` | [coverage](https://github.com/nedbat/coveragepy) | 7.4.4 → 7.5.0, 7.11.3 → 7.12.0 | [Apache-2.0](licenses/coverage.txt) |
| `jinja-deprecated-code-removed`, `jinja-python2-dropped` | [jinja](https://github.com/pallets/jinja) | 3.0.3 → 3.1.0, 2.11.3 → 3.0.0 | [BSD-3-Clause](licenses/jinja.txt) |
| `jsonschema-error-tree-assignment`, `jsonschema-schema-format-check` | [jsonschema](https://github.com/python-jsonschema/jsonschema) | 4.19.2 → 4.20.0, 4.16.0 → 4.17.0 | [MIT](licenses/jsonschema.txt) |
| `marshmallow-ordered-deprecated`, `marshmallow-timedelta-nan` | [marshmallow](https://github.com/marshmallow-code/marshmallow) | 3.25.1 → 3.26.0, 4.3.1 → 4.4.0 | [MIT](licenses/marshmallow.txt) |
| `pluggy-public-type-names`, `pluggy-teardown-warning` | [pluggy](https://github.com/pytest-dev/pluggy) | 1.2.0 → 1.3.0, 1.3.0 → 1.4.0 | [MIT](licenses/pluggy.txt) |
| `rich-group-renamed`, `rich-text-tab-size` | [rich](https://github.com/Textualize/rich) | 10.6.0 → 10.7.0, 13.4.2 → 13.5.0 | [MIT](licenses/rich.txt) |
| `starlette-decorators-deprecated`, `starlette-gzip-in-thread` | [starlette](https://github.com/encode/starlette) | 0.22.0 → 0.23.0, 1.3.1 → 1.4.0 | [BSD-3-Clause](licenses/starlette.txt) |
| `typer-click-82-testing`, `typer-help-in-order` | [typer](https://github.com/fastapi/typer) | 0.15.4 → 0.16.0, 0.12.5 → 0.13.0 | [MIT](licenses/typer.txt) |
| `websockets-fragment-limit`, `websockets-limits-by-variable` | [websockets](https://github.com/python-websockets/websockets) | 17.3 → 17.4, 12.0 → 13.0 | [BSD-3-Clause](licenses/websockets.txt) |

Quoted documentation text belongs to its authors and is used under those licences. Using
it does not mean any of these projects reviewed or endorses this work.
