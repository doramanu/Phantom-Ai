# Second study results

28 December 2026. The [exam](EXAM_RESULTS.md) left one goal open: does Phantom find **more**
wrong statements than simply watching the cited text for edits? This study asked only that, on
80 releases of 45 projects, with [rules fixed beforehand](SECOND_STUDY_PLAN.md).

**The goal is not proven, and the result points the other way.** Phantom found 37 of the 71
wrong statements, watching the cited text found 43.

| The rule | Result |
|---|---|
| Phantom finds more, and the whole 95% range of the difference is above zero | 52% against 61%, range -21 to +3 points: **not proven** |

The range still reaches above zero, so this does not prove that watching finds more either.

What did hold up: **Phantom's alarms are right far more often.** 37 of its 49 alarms were right
(76%), against 44% for watching and 51% for asking about every statement.

## All methods

605 settled statements. 71 of them became wrong, 28 of those *hidden*: the cited text itself
did not change.

| Method | Found | Hidden found | Alarms that were right | Questions |
|---|---|---|---|---|
| A. Recheck everything | **55 of 71** (77%, 64 to 90%) | 13 of 28 (46%) | 55 of 107 (51%, 42 to 61%) | 611 |
| B. Watch cited text | 43 of 71 (61%, 46 to 74%) | 0 of 28 | 43 of 97 (44%, 31 to 59%) | 0 |
| C. Search from the change | 51 of 71 (72%, 58 to 85%) | 9 of 28 (32%) | 51 of 89 (57%, 47 to 67%) | 346 |
| Phantom | 37 of 71 (52%, 37 to 66%) | 7 of 28 (25%) | **37 of 49** (76%, 62 to 87%) | 168 |
| Names | 8 of 71 (11%, 2 to 21%) | 1 of 28 (4%) | 8 of 9 | 0 |

The ranges (95%) come from drawing whole releases again at random, 10,000 times. Phantom is
14 to 35 points ahead of method A in the share of right alarms.

## Other ways of counting, which decide nothing

| Counted as | Phantom against watching | Range of the difference |
|---|---|---|
| Drawing whole projects | 37 against 43 of 71 | -20 to +3 points |
| Only the 21 releases after March 2026 | 10 against 10 of 15 | -18 to +22 points |
| Both studies together | 51 against 52 of 88 | -14 to +12 points |

## What it says

1. **The exam was too kind to Phantom.** It found 82% of the wrong statements there and 52%
   here. The share of right alarms fell less: from 93% to 76%.
2. **It is cautious, and that costs finds.** Of its 34 misses, it called 24 statements true and
   10 unsure. It raised 12 false alarms, watching the cited text 54.
3. **The two see different things.** 7 wrong statements were found by Phantom and not by
   watching, 13 by watching and not by Phantom.
4. **Asking about every statement found the most** (77%), for more than three times Phantom's
   questions, and every second alarm was false.
5. **Hidden statements stay hard.** Watching can never see them. Phantom saw 7 of 28.

Why it did worse than in the exam was not tested. One possible reason: these releases and
projects are different, and statements were picked close to the changes.

## How it ran

- **Version:** frozen before the run; the fingerprints are in
  [`frozen.json`](../apps/api/evals/drift/study/second/frozen.json). Phantom was not changed
  after the exam's freeze.
- **Model:** `gemini-3.5-flash-lite`, named exactly.
- **Over several days,** because of the free daily limit and one restart of the computer. No
  question with a reply was asked again, and no result was shown before all methods were done.
- The search for renamed names that Phantom has now was added later and is not in these numbers.

## Limits

- The [changes to the plan](SECOND_STUDY_PLAN.md#changes-to-this-plan) apply. Above all, the
  statements were not chosen blind.
- The same hands built Phantom, chose the statements and wrote the checks.
- Only Python projects, one small model, one run.
- These releases have been looked at, so they cannot serve as an exam again.

Reproduce the table without any keys, from the saved replies:
`cd apps/api && uv run python -m evals.drift.results second`
