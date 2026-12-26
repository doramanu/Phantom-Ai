# Exam results

24 December 2026. The exam is the final result of step 7: 24 releases that Phantom was never
improved on. The [study plan](STUDY_PLAN.md) fixed the rules, the measures and the three
success signals before any method ran.

**Two of the three signals passed and one failed.** Phantom found 14 of 17 wrong statements,
and 14 of its 15 alarms were right. That it finds *more* than simply watching the cited text
is **not proven**.

## The signals

| Signal, as fixed in the plan | Needed | Result | |
|---|---|---|---|
| 1. The problem is real | watching the cited text misses at least 30% | misses 8 of 17 (47%) | passed |
| 2. Phantom helps | finds more than that, whole range above zero | 14 against 9, but the range goes from -12 to +57 points | **failed** |
| 3. Phantom is worth reading | more of its alarms are right than with method A | 93% against 52%, range +24 to +65 points | passed |

## All methods

173 settled statements. 17 of them became wrong, 8 of those *hidden*: the cited text itself
did not change.

| Method | Found | Hidden found | Alarms that were right | Questions |
|---|---|---|---|---|
| A. Recheck everything | **15 of 17** (88%, 62 to 100%) | 6 of 8 | 15 of 29 (52%, 27 to 74%) | 176 |
| B. Watch cited text | 9 of 17 (53%, 31 to 82%) | 0 of 8 | 9 of 25 (36%, 17 to 62%) | 0 |
| C. Search from the change | 12 of 17 (71%, 47 to 100%) | 3 of 8 | 12 of 25 (48%, 27 to 69%) | 103 |
| Phantom | 14 of 17 (82%, 56 to 100%) | 6 of 8 | **14 of 15** (93%, 75 to 100%) | 49 |
| Names | 2 of 17 (12%, 0 to 26%) | 1 of 8 | 2 of 2 | 0 |

The ranges (95%) come from drawing whole releases again at random, 10,000 times. For the
hidden statements they say almost nothing (0 to 100% for A, C and Phantom), so they are left
out, and so is the range of a perfect score.

## What it says

1. **Phantom's alarms can mostly be trusted.** Method A raised 14 false alarms, Phantom one.
2. **It pays for that with one miss more than A**, and asks 49 questions instead of 176.
3. **Its scores held up on unseen releases:** 82% found after 91% in
   [practice](PRACTICE_RESULTS.md), and 93% right alarms after 91%.
4. **Watching the cited text is not enough.** Almost half of the wrong statements were hidden, and
   by definition it cannot see those. Phantom found 6 of the 8, in three releases.

## Why the second signal failed

The 17 wrong statements sit in only 10 of the 24 releases. Phantom's lead comes from three of
them (Jinja 3.1, the Black action and attrs), and in one other (pluggy) watching the text did
better. When releases are drawn again at random, those three are sometimes missing, and then
the lead is gone. The plan warned about this before the exam. It does not show that Phantom is
no better, only that this exam is too small to prove it. No release is added now to change that.

## Phantom's mistakes

All three missed statements were called true, although the release note had what was needed:

| Release | Statement | What the note says |
|---|---|---|
| pluggy | The result given to an old-style wrapper is a `pluggy._callers._Result` | renamed to `Result` |
| Rich | `expand_tabs` uses tabs of 8 characters by default | the default of `Text.tab_size` is now `None` |
| Starlette | `GZipMiddleware` has two options | it accepts a new third one |

The false alarm was on Jinja 3.0. The note says that imported *macros* can now read global
variables, and Phantom took that for all variables of the template.

For 10 more statements Phantom answered "unsure". None of them had become wrong.

## Releases made after the model

The model's makers give March 2026 as the end of its knowledge
([model card](https://deepmind.google/models/model-cards/gemini-3-5-flash-lite/)). Only 3 of
the 24 releases are newer, with one wrong statement between them. That is too few for a result
of their own. For the record: **no method found that one statement**. So it is still open how
much the scores profit from the model having read about the older releases.

## How it ran

- **Version:** commit `dd22280` (named `91c598e` before old settings were taken out of
  the history on 26 December), frozen on 23 December 2026. The exam only opens when every
  frozen file is unchanged (`evals/drift/study/frozen.json`).
- **Model:** `gemini-flash-lite-latest` stood for `gemini-3.5-flash-lite`, the same as on the
  day of freezing. This was checked with one question right before the start.
- **One interruption.** After all 49 of Phantom's questions and 34 single ones, the service
  refused more for a while (15 questions per minute, and a busy server). A few minutes later
  the run went on with the 142 that had no reply. No question with a reply was asked again.
- **Method B's result was seen early.** B needs no model, so the program prints it without a
  run. That happened on 23 December, some hours after the freeze, and once more on 24 December.
  Nothing that can change an answer was touched after that, but it means that signal 1 was
  known before the exam ran.

## Limits

- 17 wrong statements are few. Every range here is wide.
- Each question was asked once. Another run could give slightly different numbers.
- The [weak points in the plan](STUDY_PLAN.md#known-weak-points) hold here too: the same people
  built Phantom and chose the statements, and only Python projects were used.
- Now that these releases have been looked at, they cannot serve as an exam again. A new claim
  needs new releases.

Reproduce the table without any keys, from the saved replies:
`cd apps/api && uv run python -m evals.drift.study --group exam`
