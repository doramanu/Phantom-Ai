# How the correct answers are found

To score a method we need the correct answer for every sentence: after the update, is it
still true? No person or language model gives that answer. **The software does.**

Each sentence is written as a small program, a *check*. The check runs twice: once with
the old version of the library installed and once with the new one.

| Old version | New version | Answer |
|---|---|---|
| Sentence holds | Sentence holds | Still true |
| Sentence holds | It fails, **and** the new behaviour is shown | Now wrong |
| Sentence holds | It fails, but nothing shows why | Left out |
| Does not hold | Anything | Left out: the check or the sentence is faulty |

The third row matters. A check can fail because of a typing mistake, so a failure alone
is never counted as proof.

Some sentences cannot be run, such as advice ("a virtual environment is recommended").
They are left out of the scores, with the reason written next to them.

## Run it

```bash
cd apps/api
uv run python -m evals.drift.oracle            # find the answers and save them
uv run python -m evals.drift.oracle --check    # run again, fail if an answer differs
uv run python -m evals.drift                   # score the methods, no keys needed
```

It downloads the libraries into throwaway environments. Checks that need a web server use
one on this computer. The `uv` sentences are about macOS folders, so a GitHub workflow
runs them on a Mac.

Checks: [`evals/drift/oracle/checks`](../apps/api/evals/drift/oracle/checks). Recorded
answers: [`results.json`](../apps/api/evals/drift/oracle/results.json).

## What running found that reading did not

- **Flask 2.2.0 changed a default without announcing it.** The environment name became
  `development` when nothing is set. The release note does not mention it.
- **Click 8.2.0 keeps an old class only in appearance.** `issubclass(Group, MultiCommand)`
  still says yes, but `Group` is no longer built on it.
- **Rich 13.5.0 broke a call that its guide still described.** `Text.expand_tabs()` without a
  size stopped with an error; the text next to it still said "Defaults to 8".
- **The websockets 12.0 guide was wrong before the next release.** It promised room for 256
  headers of 4,096 bytes. The software allowed 128 headers of 8,192 bytes. Such sentences are
  left out, because no release in the study made them wrong.

## Limits

- The checks were written with a language model's help. A weak check could say "still
  true" when it should not. Everyone can read and re-run them.
- One check covers one sentence in one situation, not every situation.
- Checks were corrected after their first run where they tested the wrong thing. That
  happened before any method was scored.
- Leaving out advice means the results say nothing about advice going out of date.
