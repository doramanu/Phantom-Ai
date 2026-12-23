# Step 1 results: the small test

22 December 2026. 12 real changes, 93 statements. Running the software settled 81 of
them: 29 became wrong, 52 stayed true. The other 12 were
[left out](DRIFT_ANSWERS.md).

| Method | Wrong statements found | Hidden ones found | Alarms that were right | Model calls |
|---|---|---|---|---|
| A. Recheck everything | **26 of 29** (90%) | **6 of 9** | 26 of 46 (57%) | 93 |
| B. Watch cited text | 20 of 29 (69%) | 0 of 9 | 20 of 36 (56%) | 0 |
| C. Search from the change | 22 of 29 (76%) | 2 of 9 | 22 of 39 (56%) | 67 |

*Hidden* means the statement became wrong although the passage it cited did not change.

## What it says

1. **The problem is real in this data.** Watching the cited text missed 9 of 29 wrong
   statements.
2. **Our own idea, method C, is not good enough yet.** It still made 72% of the calls and
   found only 2 of the 9 hidden ones. It picks statements that share words with the
   change, and hidden ones often share none.
3. **Every method raises too many false alarms.** Almost half are wrong. At least 7 of
   the 20 false alarms from A are about features that were only *deprecated*: they still
   work, but the model called the statement wrong.

## The signals written down beforehand

| Signal | Needed | Result |
|---|---|---|
| Hidden cases found | at least 8 | 9 |
| Wrong statements missed by watching cited text | at least 30% | 31% |

Both pass, **but only just**. One different answer could flip either of them.

## What comes next

- Use method A as the starting point for step 3. Our guides are small enough for it.
- Check each alarm by running code before showing it, since that removes false alarms the
  model cannot.
- Improve C by comparing meaning, not words, and test it on **new** changes. Tuning it on
  these 12 would only teach it this test.

## Limits

- Small and picked by hand. The hidden cases come from 5 of the 12 changes, and some are
  near-copies of each other, so 9 is less evidence than it sounds.
- Two free models answered: `qwen3.8-27b` 64 statements and `gemini-flash-lite` 29, because
  the first was sometimes busy. Each statement was asked once.
- All methods reuse the same saved replies, so their differences come from *which*
  statements they check, not from luck.

Reproduce it without any keys: `cd apps/api && uv run python -m evals.drift`

## The checker built for step 3, on the same 12 changes

The app asks about up to 8 statements at once, demands a quote from the change, and gives
every alarm a second, sceptical look.

| | Wrong statements found | Hidden ones found | Alarms that were right |
|---|---|---|---|
| Method A above | **26 of 29** (90%) | **6 of 9** | 26 of 46 (57%) |
| App, first look only | 23 of 29 (79%) | 5 of 9 | 23 of 39 (59%) |
| App, listed as *Now wrong* | 21 of 29 (72%) | 4 of 9 | **21 of 29** (72%) |
| App, *Now wrong* or *Needs a look* | 24 of 29 (83%) | 5 of 9 | 24 of 46 (52%) |

- The second look helps: false alarms fell from 16 to 8. The price is two real ones, which
  moved to *Needs a look*.
- **It finds less than method A.** Two things differ, so the cause is not known: it asks
  about several statements at once, and all its answers came from the weakest free model,
  `gemini-flash-lite`, because the others were at their limits.
- An earlier run, partly answered by `qwen3.8-27b`, listed 17 of 29 with 17 of 22 alarms
  right and 6 of 9 hidden ones. So results move by several statements from run to run.
- The checker was built while looking at these 12 changes. This shows progress, not how
  well it does on changes it has never seen.

Reproduce it: `uv run python -m evals.drift.evidence`

## Step 4: testing the alarms and finding the release

The app has a model write a small test for each alarm and runs it on real releases. Here it
got the checker's 42 alarms on 11 of these changes (the 12th needs a Mac). 22 of the 42 were
really wrong. The true answers come from the checks written by hand, which the model never
saw.

| Outcome of the test | Alarms | Right |
|---|---|---|
| Confirmed: right in the old release, wrong in the new | 12 | **10** (83%) |
| Maybe a false alarm: still behaves the old way | 18 | 13 (72%) |
| No clear answer | 12 | |

- **Before testing, 52% of these alarms were right. Of the confirmed ones, 83% were.**
- **The right release was found in 10 of 11 searches** over 14 to 28 releases each. The other
  one was a weak test that noticed a later, different change.
- A cleared alarm is not safe to ignore: 5 of the 18 were really wrong. Some tests only show
  that an old setting can still be set, not that it still does anything.
- Both false confirmations are about details: the behaviour did change, but not in a way that
  makes the claim wrong.
- The first attempt confirmed 8 (7 right), cleared 11 (8 right) and gave no clear answer for
  23. The clearer rules and the second try were added after seeing that, so these numbers
  are progress on known cases, not proof for new ones.
- All tests were written by the weakest free model, `gemini-flash-lite`.

The tests are in `apps/api/evals/drift/release_jobs.json`. Score them again with
`uv run python -m evals.drift.release_tests`.

## Step 5: suggesting a corrected sentence

The app rewrites a wrong sentence and shows it for approval. This was tried on all 46 alarms
of the first checker: 28 on 22 December, the other 18 a day later when the free limits were
back. One person's reading (the author's tool, not an independent reader) decided what counts
as good.

| | Alarms | Sentence written | Good | Not written |
|---|---|---|---|---|
| Really wrong | 24 | 15 | **8** | 9 |
| False alarm | 22 | 9 | not judged | 13 |

- **Good**: right after the change and it fits its place, such as `BaseCommand.main` to
  `Command.main`, or `allow_redirects` to `follow_redirects`.
- **Of the 7 others, 4 fail because of the text around them.** The new words are
  true, but the next line no longer follows from them. The model sees the cited words, not
  the paragraph. Two are simply not right: one names an unrelated class, and one says that a
  removed setting accepts "a filename". One only says "(removed)".
- **The release test cannot be trusted to approve a sentence.** It passed for 6 of the 15:
  three good sentences and three others. It shows that the old sentence is out of date, not
  that the new one is right. The page and the pull request therefore ask for a careful read,
  whatever the test says.
- For 13 of the 22 false alarms no sentence was written, because the model noticed that the
  old one is still right.
- The question to the model was changed twice after seeing early answers on these cases, and
  the last 18 were checked by the improved checker. So this is progress on known cases, not
  proof for new ones.

The sentences are in `apps/api/evals/drift/fixes.json`. Count them again with
`uv run python -m evals.drift.fixes`.
