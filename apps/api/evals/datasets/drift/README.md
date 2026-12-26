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
| Second study | 80 | 71 | 534 | 6 | [One open question](../../../../../docs/SECOND_STUDY_PLAN.md), run once |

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

### Second study

| Files (in `second/`) | Project | Versions | Licence |
|---|---|---|---|
| `apispec-default-metadata`, `apispec-map-type-function` | [apispec](https://github.com/marshmallow-code/apispec) | 4.7.1 → 5.0.0, 5.2.2 → 6.0.0 | [MIT](licenses/apispec.txt) |
| `apscheduler-jitter-later-only` | [apscheduler](https://github.com/agronholm/apscheduler) | 3.6.3 → 3.7.0 | [MIT](licenses/apscheduler.txt) |
| `argon2-cffi-rehash-bytes`, `argon2-cffi-rfc-defaults` | [argon2-cffi](https://github.com/hynek/argon2-cffi) | 23.1.0 → 25.1.0, 21.1.0 → 21.2.0 | [MIT](licenses/argon2-cffi.txt) |
| `arrow-timestamp-now-method`, `arrow-zoneinfo-timezones` | [arrow](https://github.com/arrow-py/arrow) | 0.17.0 → 1.0.0, 1.3.0 → 1.4.0 | [Apache-2.0](licenses/arrow.txt) |
| `blinker-old-names-removed`, `blinker-receiver-order-cleanup` | [blinker](https://github.com/pallets-eco/blinker) | 1.8.2 → 1.9.0, 1.6.3 → 1.7.0 | [MIT](licenses/blinker.txt) |
| `filelock-soft-lock-meets-lease`, `filelock-soft-mode-and-tuning` | [filelock](https://github.com/tox-dev/filelock) | 4.3.3 → 4.4.0, 4.6.2 → 4.7.0 | [MIT](licenses/filelock.txt) |
| `frozenlist-deepcopy-support` | [frozenlist](https://github.com/aio-libs/frozenlist) | 1.6.2 → 1.7.0 | [Apache-2.0](licenses/frozenlist.txt) |
| `h2-flow-control-and-headers` | [h2](https://github.com/python-hyper/h2) | 4.3.0 → 4.4.0 | [MIT](licenses/h2.txt) |
| `httpcore-async-optional`, `httpcore-https-proxies` | [httpcore](https://github.com/encode/httpcore) | 0.18.0 → 1.0.0, 0.17.3 → 0.18.0 | [BSD-3-Clause](licenses/httpcore.txt) |
| `hypercorn-shutdown-and-keep-alive`, `hypercorn-wsgi-and-asgi2` | [hypercorn](https://github.com/pgjones/hypercorn) | 0.12.0 → 0.13.0, 0.13.2 → 0.14.0 | [MIT](licenses/hypercorn.txt) |
| `itsdangerous-lazy-sha1` | [itsdangerous](https://github.com/pallets/itsdangerous) | 2.1.2 → 2.2.0 | [BSD-3-Clause](licenses/itsdangerous.txt) |
| `janus-close-and-join` | [janus](https://github.com/aio-libs/janus) | 1.1.0 → 1.2.0 | [Apache-2.0](licenses/janus.txt) |
| `markdown-abbr-tree-processor`, `markdown-inline-search-resumes` | [markdown](https://github.com/Python-Markdown/markdown) | 3.6 → 3.7, 3.10.3 → 3.11.0 | [BSD-3-Clause](licenses/markdown.txt) |
| `markdown-it-py-token-dataclass`, `markdown-it-py-url-normalising` | [markdown-it-py](https://github.com/executablebooks/markdown-it-py) | 2.0.1 → 2.1.0, 1.1.0 → 2.0.0 | [MIT](licenses/markdown-it-py.txt) |
| `markupsafe-missing-placeholder`, `markupsafe-strip-not-escaped` | [markupsafe](https://github.com/pallets/markupsafe) | 2.0.1 → 2.1.0, 2.1.5 → 3.0.0 | [BSD-3-Clause](licenses/markupsafe.txt) |
| `mistune-markdown-renderer-plugins`, `mistune-v3-redesign` | [mistune](https://github.com/lepture/mistune) | 3.3.4 → 3.4.0, 2.1.0 → 3.0.0 | [BSD-3-Clause](licenses/mistune.txt) |
| `msgspec-keys-buffers-errors`, `msgspec-memoryview-and-patterns` | [msgspec](https://github.com/jcrist/msgspec) | 0.22.0 → 0.23.0, 0.19.0 → 0.20.0 | [BSD-3-Clause](licenses/msgspec.txt) |
| `multidict-popitem-istr-keys` | [multidict](https://github.com/aio-libs/multidict) | 6.2.0 → 6.3.0 | [Apache-2.0](licenses/multidict.txt) |
| `nox-default-sessions-micromamba`, `nox-parallel-and-discovery` | [nox](https://github.com/wntrblm/nox) | 2024.03.02 → 2024.04.15, 2026.07.11 → 2026.08.10 | [Apache-2.0](licenses/nox.txt) |
| `pendulum-parse-and-locale-formats` | [pendulum](https://github.com/python-pendulum/pendulum) | 3.2.0 → 3.3.0 | [MIT](licenses/pendulum.txt) |
| `pip-tools-help-and-upload-date`, `pip-tools-strip-extras` | [pip-tools](https://github.com/jazzband/pip-tools) | 7.5.3 → 7.6.0, 7.2.0 → 7.3.0 | [BSD-3-Clause](licenses/pip-tools.txt) |
| `platformdirs-macos-config`, `platformdirs-private-directories` | [platformdirs](https://github.com/tox-dev/platformdirs) | 2.6.2 → 3.0.0, 4.11.15 → 4.12.0 | [MIT](licenses/platformdirs.txt) |
| `psutil-installed-tests`, `psutil-process-iter-identity` | [psutil](https://github.com/giampaolo/psutil) | 7.1.3 → 7.2.0, 6.0.0 → 6.1.0 | [BSD-3-Clause](licenses/psutil.txt) |
| `pygments-html-quotes-literal`, `pygments-html-wrap-method` | [pygments](https://github.com/pygments/pygments) | 2.20.0 → 2.21.0, 2.11.2 → 2.12.0 | [BSD-2-Clause](licenses/pygments.txt) |
| `pyparsing-legacy-name-warnings`, `pyparsing-parse-errors-and-testing` | [pyparsing](https://github.com/pyparsing/pyparsing) | 3.2.5 → 3.3.0, 3.1.4 → 3.2.0 | [MIT](licenses/pyparsing.txt) |
| `pytest-asyncio-event-loop-mark`, `pytest-asyncio-strict-fixtures` | [pytest-asyncio](https://github.com/pytest-dev/pytest-asyncio) | 0.21.1 → 0.22.0, 0.24.0 → 0.25.0 | [Apache-2.0](licenses/pytest-asyncio.txt) |
| `pytest-cov-consistent-total`, `pytest-cov-json-report` | [pytest-cov](https://github.com/pytest-dev/pytest-cov) | 7.0.0 → 7.1.0, 4.0.0 → 4.1.0 | [MIT](licenses/pytest-cov.txt) |
| `pytest-mock-introspection-reduced` | [pytest-mock](https://github.com/pytest-dev/pytest-mock) | 3.16.1 → 3.17.0 | [MIT](licenses/pytest-mock.txt) |
| `pytest-xdist-auto-workers-groups`, `pytest-xdist-loadscope-order` | [pytest-xdist](https://github.com/pytest-dev/pytest-xdist) | 3.8.0 → 3.9.0, 3.7.0 → 3.8.0 | [MIT](licenses/pytest-xdist.txt) |
| `python-dotenv-list-format`, `python-dotenv-run-and-find` | [python-dotenv](https://github.com/theskumar/python-dotenv) | 0.20.0 → 0.21.0, 1.0.1 → 1.1.0 | [BSD-3-Clause](licenses/python-dotenv.txt) |
| `quart-sessions-limits-run`, `quart-werkzeug-exceptions-flashes` | [quart](https://github.com/pallets/quart) | 0.20.0 → 0.21.0, 0.14.1 → 0.15.0 | [MIT](licenses/quart.txt) |
| `requests-chardet-prepared-proxies`, `requests-redirects-proxies-digest` | [requests](https://github.com/psf/requests) | 2.25.1 → 2.26.0, 2.33.1 → 2.34.0 | [Apache-2.0](licenses/requests.txt) |
| `responses-reset-while-active`, `responses-retry-and-json-lists` | [responses](https://github.com/getsentry/responses) | 0.19.0 → 0.20.0, 0.21.0 → 0.22.0 | [Apache-2.0](licenses/responses.txt) |
| `respx-call-response` | [respx](https://github.com/lundberg/respx) | 0.19.3 → 0.20.0 | [BSD-3-Clause](licenses/respx.txt) |
| `stamina-testing-mode-added`, `stamina-timeout-zero-warning` | [stamina](https://github.com/hynek/stamina) | 24.2.0 → 24.3.0, 25.2.0 → 26.1.0 | [MIT](licenses/stamina.txt) |
| `svcs-factory-gets-container`, `svcs-pyramid-moved-out` | [svcs](https://github.com/hynek/svcs) | 23.6.0 → 23.7.0, 26.1.0 → 26.2.0 | [MIT](licenses/svcs.txt) |
| `textual-anchor-on-container`, `textual-ansi-colors-and-input` | [textual](https://github.com/Textualize/textual) | 3.7.1 → 4.0.0, 0.79.1 → 0.80.0 | [MIT](licenses/textual.txt) |
| `tomlkit-custom-encoders`, `tomlkit-encoder-parameters` | [tomlkit](https://github.com/python-poetry/tomlkit) | 0.11.8 → 0.12.0, 0.13.3 → 0.14.0 | [MIT](licenses/tomlkit.txt) |
| `tox-missing-interpreter-default`, `tox-optional-environments` | [tox](https://github.com/tox-dev/tox) | 4.55.1 → 4.56.0, 4.35.0 → 4.36.0 | [MIT](licenses/tox.txt) |
| `trio-channel-close`, `trio-idna-hostnames` | [trio](https://github.com/python-trio/trio) | 0.17.0 → 0.18.0, 0.34.0 → 0.35.0 | [MIT or Apache-2.0](licenses/trio.txt) |
| `uvicorn-process-monitoring`, `uvicorn-websockets-default` | [uvicorn](https://github.com/encode/uvicorn) | 0.29.0 → 0.30.0, 0.49.0 → 0.50.0 | [BSD-3-Clause](licenses/uvicorn.txt) |
| `virtualenv-xonsh-activator` | [virtualenv](https://github.com/pypa/virtualenv) | 21.2.4 → 21.3.0 | [MIT](licenses/virtualenv.txt) |
| `webargs-argument-passing`, `webargs-async-decorators` | [webargs](https://github.com/marshmallow-code/webargs) | 8.2.0 → 8.3.0, 8.1.0 → 8.2.0 | [MIT](licenses/webargs.txt) |
| `werkzeug-form-limit-cache-control`, `werkzeug-json-cookies-auth` | [werkzeug](https://github.com/pallets/werkzeug) | 3.0.6 → 3.1.0, 2.2.3 → 2.3.0 | [BSD-3-Clause](licenses/werkzeug.txt) |
| `yarl-join-empty-path`, `yarl-suffix-encoding` | [yarl](https://github.com/aio-libs/yarl) | 1.9.11 → 1.10.0, 1.18.3 → 1.19.0 | [Apache-2.0](licenses/yarl.txt) |

Quoted documentation text belongs to its authors and is used under those licences. Using
it does not mean any of these projects reviewed or endorses this work.
