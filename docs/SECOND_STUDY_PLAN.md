# The plan for a second study

Written on 26 December 2026, **before** any new release was read or any method ran on one.
Later changes go to the bottom, with the reason.

## The question

The [exam](EXAM_RESULTS.md) left one goal unproven: does Phantom find **more** wrong statements
than simply watching the cited text for edits? This study asks only that. Phantom is not changed
for it: the same frozen checker and the same model take part.

## Why the first exam could not answer it

Only 10 of its 24 releases had a wrong statement. [`power.py`](../apps/api/evals/drift/power.py)
plays 400 imaginary studies of each size, drawn from the exam's own releases, and counts how
often one would prove the lead:

| Releases with a wrong statement | Lead as in the exam | Half that lead | No lead |
|---|---|---|---|
| 10 (the first exam) | 28% | 12% | 4% |
| 20 | 59% | 14% | 4% |
| 30 | 76% | 20% | 2% |
| **40 (this study)** | **83%** | 28% | 4% |
| 50 | 94% | 31% | 2% |

So the first exam had about a 1 in 4 chance, even if the lead is real. The last column shows
that the rule seldom "proves" a lead that is not there.

**If the real lead is only half as big, this study will probably not prove it either.** Leads
from small studies are often too big, so this can happen.

## Which releases

1. **45 projects that no method has seen:** 9 that the first draw had put into the exam group but
   that were never read, and 36 new ones, found by counting usable release notes. Their licences
   allow quoting. The list and the order, drawn by chance with a fixed starting number, are
   saved before the first note is read.
2. The same rules for a suitable release as in the [first plan](STUDY_PLAN.md), and at most
   **3 per project**. If a project has a release from after March 2026, the end of the model's
   knowledge, one of those comes first.
3. **When to stop:** at 40 releases with at least one wrong statement, or at 110 releases,
   whichever comes first. In the exam 10 of 24 had one, so about 96 are expected.
4. Every release that is read and not taken is recorded with the reason.

The stop depends only on what the software does, never on how a method did. Watching the cited
text needs no model, so its result could be seen early, as happened last time. This time the
program refuses to show any method's result until all of them are finished.

## Which statements

As before: 6 to 8 per release, quoted from the project's own guides at the old version, each with
a check that runs on both versions. The software gives the answer. All checks are finished and
saved before any method runs.

## What decides

**Proven** means: Phantom finds more of the wrong statements than watching the cited text, and the
whole 95% range of the difference, from drawing whole releases again 10,000 times, is above zero.
Otherwise the report says "not proven" again. There is one run, no added releases afterwards and
no other way of counting.

Also reported, but they decide nothing:

- the share of right alarms, against asking about every statement,
- hidden statements, and releases from after March 2026, each on their own,
- the same range when whole *projects* are drawn instead of releases,
- both studies together.

## How it runs

- The first exam's files stay untouched. This study gets its own folder, its own lock and its
  own list of file fingerprints, saved before the run.
- The model is `gemini-3.5-flash-lite`, named exactly this time. If it is gone, the study stops
  and this plan is changed openly before going on.
- About 900 questions, at most 15 a minute. If the free daily limit is reached, it goes on the
  next day. No question that has a reply is asked again.
- Other projects are only read. Nothing is sent to them.

## Weak points that stay

- The same hands build Phantom, choose the statements and write the checks.
- Only Python projects, only notes of moderate length, and statements aimed at the change.
- One small model. The result says nothing about bigger ones.

## Changes to this plan

All of these were written down on 26 December 2026, **before** any method ran.

1. **The statements were not chosen blind.** For most releases, the code changes were seen
   before the statements were picked, sometimes also new docstrings, a trial run of both versions
   or a later guide of the same project. The plan did not promise otherwise, but it matters:
   statements close to the change are more likely than in a random sample of a guide. It affects
   all five methods, because they answer the same statements.
2. **Statements left out in the review.** Five were taken out because it was not clear enough what
   they claim, or because the new text of the very same passage had been seen first. Each has its
   reason in its check file. Three releases lost their only wrong statement this way. A sixth was
   left out because it did not hold on the old version either.
3. **How strictly a sentence is read.** "Supported are A, B and C" counts as wrong when D is added,
   and "you need to" counts as wrong when it is no longer needed. The same rule was used everywhere.
4. **86 releases were prepared, 80 are in the study.** The rule above stops at the 40th release
   with a wrong statement. The other six are not used and not in the repository.
5. **Everything was measured on Windows with Python 3.12.** A few statements are about Windows
   only. Old versions that do not run there were passed over, with the reason recorded.
6. **One look at an edit.** After all answers were fixed, a file listing showed for one release
   (`janus-close-and-join`) which of its passages had been edited. Nothing was changed after that.

Passed-over releases: [`second_skipped.json`](../apps/api/evals/drift/second_skipped.json).
