# Roadmap: Phantom Docs Maintainer

## The job

When software changes, Phantom finds the guides that became wrong, shows why and since
when, fixes them, tests the fix, and opens a draft pull request after you approve it.

The case that matters most: **a guide becomes wrong although nobody edited the sentence
it relied on.** A new rule somewhere else is enough.

> Guide: "Failed requests are retried 3 times."
> New code: payment requests are never retried.
> The guide is now wrong, and checking only its own source would miss it.

## Research question

Does searching *outwards from what changed* find more stale statements than watching the
cited text, while checking fewer statements than rechecking everything?

| Method | What it does |
|---|---|
| A. Recheck everything | Judge every saved statement after each change |
| B. Watch cited text | Flag a statement only when its own source changed |
| C. Search from the change | B, plus judge statements that the new text could affect |

## Order of work

| Step | What gets built | Done when |
|---|---|---|
| 0. Clean up | Merge approvals, fix known bugs, read the closest work | The base works |
| 1. Small test | 12 real changes, about 96 statements, methods A, B, C | We know what to do next |
| 2. Remember | Document versions, statements and their sources | A new version shows what changed |
| 3. Find | The method that won step 1 | It shows the old and new evidence |
| 4. Since when | The **release** that made it wrong; a commit only if proven | It says "true in v1.4, false in v1.5" |
| 5. One checked patch | Fix, test, approve, open one draft pull request | The whole path works once |
| 6. Run by itself | Saved progress, restart after a crash, morning report | No repeated or lost work |
| 7. Full study | About 50 changes; some projects kept unseen until the end | Honest results with ranges |
| 8. Voice | "What changed?" spoken and answered | Built while the exam waits; it changes no result |
| 9. Publish | Demo, report, dataset, fixes sent to real projects | Someone else reproduces a result |

**Where we are:** step 1 is done ([results](PILOT_RESULTS.md)), and so is step 2: versions,
changes and statements. Step 3 is built: every statement is judged against a release note
and shown with the old and new evidence, but it still misses some hidden cases. Step 4 is
built for Python and JavaScript packages: each alarm gets a small test that runs on old and
new releases, which confirms it and names the release. It finds releases, not commits. Step 5 is built:
Phantom suggests a corrected sentence and opens one draft pull request after approval.
Step 6 is built: Phantom looks for new releases, works through a saved list by itself, and
writes a report. It runs while the app is running, or twice a day on GitHub's
machines. Step 7 is done:
under [rules fixed beforehand](STUDY_PLAN.md), the checker was improved on 14 more releases
([practice results](PRACTICE_RESULTS.md)) and then took the exam on 24 unseen ones
([exam results](EXAM_RESULTS.md)). It found 14 of 17 wrong statements, and 14 of its 15 alarms
were right. That it finds more than watching the cited text is not proven. Step 8 is built: Phantom answers spoken questions about its report, and only
reads. Other AI tools can ask it too, over MCP, and are warned about outdated sentences.
A bigger [second study](SECOND_STUDY_RESULTS.md) on 80 releases did not prove it either: Phantom
found 37 of 71 wrong statements and watching the cited text 43, though Phantom's alarms were
right far more often.

## Step 1: the small test

**Data.** Real changes from public projects whose licence allows reuse. It must include
every kind of case: the cited text changed, was removed, was only reworded, was unrelated,
and the hidden case where a new rule makes an unchanged statement wrong. **Running
the software gives the answers:** each statement becomes a small check that runs on the
old and the new version. A model never decides an answer.
[How it works](DRIFT_ANSWERS.md).

**Measures.**

- **Recall:** of the statements that really became wrong, how many were flagged?
- **Precision:** of the flags, how many were right?
- Both are also reported for the hidden cases alone.
- "Unsure" answers are counted and shown separately.

**Signals to continue**, written down before any results:

- at least 8 hidden cases can be found, and
- watching cited text misses at least 30% of the stale statements.

**Result (22 December 2026):** both passed, narrowly. [Details](PILOT_RESULTS.md).

Twelve changes are a pilot, not proof. A weak result can come from how the cases were
picked, so it means "look at the selection and decide", not an automatic stop. If hidden
cases turn out to be very rare, the backup idea is a checker for mismatches across personal
documents.

## Closest work, to read before claiming anything is new

| Work | What it seems to cover |
|---|---|
| [Outdated code element references](https://link.springer.com/article/10.1007/s10664-023-10397-6) | Finds names in docs that no longer exist in code. **We should use it as a comparison** |
| [CASCADE](https://arxiv.org/abs/2604.19400) | Generates tests from documentation to find mismatches |
| [NewsEdits 2.0](https://arxiv.org/abs/2411.18811) | Predicts which news sentences will change |
| [HoH](https://arxiv.org/abs/2503.04800) | Finds test questions affected by changed text |
| [Source revocation](https://arxiv.org/abs/2612.12564) | Finds stored claims that used a removed source |
| [LLM-assisted git bisect](https://arxiv.org/abs/2511.18854) | Searches history for when a behaviour changed |

Products such as Mintlify and Promptless already update documentation from code changes.
So "a bot that updates docs" is not the contribution. The measured result on hidden
staleness is.

## Not now

Shopping, food ordering, general PC control and new agent types. They do not help answer
the research question.
