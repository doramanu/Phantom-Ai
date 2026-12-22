# Drift cases

Each JSON file is one real change in a public project, plus statements that were true
before it. A person decides for each statement whether it is still true afterwards.

```bash
cd apps/api
uv run python -m evals.drift --label    # answer the unlabelled statements
uv run python -m evals.drift            # score the "watch cited text" method
```

| Field | Meaning |
|---|---|
| `source` | Link to the real change or the fix that revealed it |
| `changes` | What was edited: text before and after |
| `facts[].text` | One statement, in plain words |
| `facts[].cited` | The exact old passage it relied on |
| `facts[].stale` | `true`: now wrong. `false`: still true. `null`: not decided |

A model may suggest statements. It never decides `stale`.

## Cases and credits

| File | From | Licence |
|---|---|---|
| `pydantic-partial-json.json` | [Pydantic](https://github.com/pydantic/pydantic), docs at v2.9.2 and v2.10.0 | MIT, Copyright (c) 2017 to present Pydantic Services Inc. and individual contributors |

Quoted documentation text belongs to its authors and is used under the licence above.
