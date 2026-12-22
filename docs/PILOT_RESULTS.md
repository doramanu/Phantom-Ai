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
