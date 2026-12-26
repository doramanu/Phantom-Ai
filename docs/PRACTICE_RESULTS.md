# Practice results

Step 7 has two groups of releases: **practice**, to improve Phantom on, and the **exam**,
which stayed locked until the checker was finished. This page is about practice only, and was
written before the exam ran. The final numbers are in the [exam results](EXAM_RESULTS.md), the
rules in the [study plan](STUDY_PLAN.md).

Practice has 14 releases with 103 settled statements. 23 of them became wrong, 6 of those
*hidden*: the cited text itself did not change. One model answered for every method,
`gemini-flash-lite-latest`.

| Method | Found | Hidden found | Alarms that were right | Questions |
|---|---|---|---|---|
| A. Recheck everything | **23 of 23** | **6 of 6** | 23 of 33 (70%, 54 to 83%) | 107 |
| B. Watch cited text | 17 of 23 (74%, 43 to 100%) | 0 of 6 | 17 of 26 (65%, 44 to 82%) | 0 |
| C. Search from the change | 21 of 23 (91%, 80 to 100%) | 4 of 6 | 21 of 27 (78%, 59 to 92%) | 64 |
| Phantom | 21 of 23 (91%, 82 to 100%) | 5 of 6 | **21 of 23** (91%, 81 to 100%) | 47 |
| Names | 3 of 23 (13%, 0 to 25%) | 0 of 6 | 3 of 4 (75%, 0 to 100%) | 0 |

The ranges (95%) come from drawing whole releases again at random. A range of a perfect
score says nothing, so it is left out.

- **Phantom's alarms are right more often than method A's**, by 9 to 38 points.
- **Method A finds more.** It asks about one statement at a time and has no second look.
- **That Phantom finds more than watching the cited text is not shown.** The difference is
  17 points, but its range goes from -6 to +46.

## Before and after

The same model and the same releases:

| Phantom | Found | Hidden found | Alarms that were right |
|---|---|---|---|
| Practice, before | 14 of 23 | 4 of 6 | 14 of 14 |
| Practice, after | **21 of 23** | 5 of 6 | 21 of 23 |
| Pilot, before | 21 of 29 | 4 of 9 | 21 of 29 |
| Pilot, after | 22 of 29 | 5 of 9 | **22 of 27** |

What changed, all of it general:

1. **Proof counts as a reader sees it.** Right alarms were dropped because the model copied
   a quote without its link targets or code marks, or shortened it with dots.
2. **The reason comes before the answer.** Models noticed their mistakes while explaining
   them, too late to correct them.
3. **An answer that cannot be read is asked for once more.** The second look sometimes came
   back in plain sentences or with a turned-around field name, and right alarms were dropped.

Two more rules were tried on practice cases and removed again, because they did not help.

## Correcting the text

In the [pilot](PILOT_RESULTS.md) most bad corrections were true but did not fit the lines
around them, because the model saw only the quoted words. Now it gets the whole paragraph to
correct, plus the lines before and after it. Both ways were tried on the same alarms of the
practice releases, with the same model and the guides as they were in the old release:

| 21 wrong statements | Text written | Good | Not good |
|---|---|---|---|
| Quoted words only | 19 | 9 | 10 |
| Whole paragraph | 14 | **12** | **2** |

*Good* means right after the change and fitting its place. One person's reading (the author's
tool, not an independent reader) decided it, and knew which text came from which way.

- **A written text can be trusted much more often**, 12 of 14 instead of 9 of 19. It still
  needs a person: one of the two bad ones says something false about `key`, the other loses a
  line of code. The app now warns when the end of a text seems to be missing.
- **For 7 statements nothing was written.** In 4 of them the model would remove the paragraph.
  The app says so and leaves it to the user, because the paragraph can be code.
- **The old second look refused good texts.** It asked whether a statement that *was true
  before* still is, but a corrected text was not true before. It now has its own question.
  This was found and changed after reading these cases, so the 12 are progress, not proof.
  Before that change 9 texts were written, and all 9 were good.

Count them again with `uv run python -m evals.drift.paragraphs`.

## Limits

- **These numbers are too kind.** The checker was improved while looking at these releases.
  Only the [exam](EXAM_RESULTS.md) shows how well it does on new ones.
- Each question was asked once. The three rounds of measuring gave 19, 20 and 21 of 23.
  Some of that is luck, not only the changes.
- Some mistakes that are left need knowledge that the release notes do not contain. In the
  pilot, for example, three statements about `nose` became wrong in a release whose notes never
  mention it.

Reproduce the practice table without any keys:
`cd apps/api && uv run python -m evals.drift.results practice`
