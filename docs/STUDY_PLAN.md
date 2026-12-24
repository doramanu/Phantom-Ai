# Step 7: the plan for the full study

Written on 23 December 2026, **before** any new change was read and before any method ran
on it. Later changes to this plan are listed at the bottom, with the reason. The exam ran on
24 December 2026: [results](EXAM_RESULTS.md).

## The question

When a new release makes a guide wrong, how many of the wrong statements does Phantom find,
and how many of its alarms are right?

## Two groups

| Group | Changes | Used for |
|---|---|---|
| Pilot | 12 (done) | Known cases. Not used for the final result |
| Practice | 14 | Improving Phantom. May be looked at as often as needed |
| Exam | 24 | The final result. The methods run on it **once**, at the end |

No project is in two groups. The step that runs the methods on the exam comes only after
Phantom is finished, and the exact version of the code is written down first.

## How the changes are picked

[`candidates.py`](../apps/api/evals/drift/candidates.py) does this, so it can be repeated.

1. 29 Python projects whose guides and release notes are public and whose licence allows
   quoting them. None was in the pilot.
2. Their feature releases (the first release of each x.y line) from 2021 to 22 December
   2026, each compared with the last release of the line before.
3. The release note must have 300 to 8,000 characters and say that something is removed,
   renamed, deprecated or behaves differently.
4. Chance, with a fixed starting number, decides which projects are practice and which are
   exam, and in which order the releases are read.
5. Going down that order, the first two suitable releases of a project are taken, until the
   group is full. Suitable means:
   - both versions install and run with Python 3.12, without internet or a paid service,
   - the old guides talk about something that the note changes,
   - at least 5 statements can be tested by running code.

Every release that is read and not taken is recorded with the reason. Whether a statement
*became wrong* is never a reason to take or drop a release.

## How the statements are picked

6 to 8 for each change, all quoted from the project's own guides at the old version (its
documentation, its README, or the code comments that the documentation displays):

- up to 4 **aimed** ones: about something the note changes, including sentences elsewhere in
  the guides that do not mention it by name,
- the rest **nearby** ones: other testable sentences from the same guides.

Each statement gets a check that runs on both versions. [The software gives the
answer](DRIFT_ANSWERS.md), never a person or a model. A check may be corrected if it tests
the wrong thing, but only before any method has run on that change.

## What is compared

| Method | What it does |
|---|---|
| A. Recheck everything | One question to the model for each statement |
| B. Watch cited text | Alarm when the quoted passage was edited or removed. No model |
| C. Search from the change | B, plus questions about statements that the change may affect |
| Phantom | The checker in the app, with its second look |
| Names | Alarm when a code name in the statement is gone from the new version. No model |

The same model answers for all of them, `gemini-flash-lite-latest`, the free model with
enough daily requests. The pilot mixed two models, which made it harder to read.

## What is measured, on the exam group

- **Found:** of the statements that became wrong, how many got an alarm. Also for the
  *hidden* ones alone, whose quoted passage did not change.
- **Right:** of the alarms, how many were about a statement that really became wrong.
- **Cost:** questions to the model.

Statements from one release are alike, so they are not independent. The ranges (95%) come
from drawing whole releases again at random, 10,000 times, not single statements.

## What would count as success

Decided now, so the goal cannot move later:

1. **The problem is real:** watching the cited text misses at least 30% of the wrong
   statements.
2. **Phantom helps:** it finds more wrong statements than watching the cited text, and the
   whole range of that difference is above zero.
3. **Phantom is worth reading:** more of its alarms are right than with method A.

If one fails, the report says so.

## The version that takes the exam

Improving stopped on 23 December 2026, after three rounds on the practice group
([results](PRACTICE_RESULTS.md)). `evals/drift/study/frozen.json` holds the exact version of
every file that can change an answer, and of the exam itself. If one of them changes, the
exam refuses to run.

`gemini-flash-lite-latest` is a moving name. On that day it stood for `gemini-3.5-flash-lite`.
If it stands for another model on the day of the exam, the report has to say so.

If the free daily limit stops the exam, it goes on the next day with the questions that have
no reply yet. No question that has a reply is asked again.

## Known weak points

- The same people, with a language model's help, build Phantom, choose the statements and
  write the checks. Chance picks the releases, but not the sentences.
- Only Python projects, only releases with notes of moderate length.
- Statements are aimed at the change on purpose, so the share of wrong ones here is higher
  than in ordinary guides. It is not an estimate of how often guides go wrong.
- The models may have read these projects during their training. Releases after the model
  was made are the fairest ones, so they are also reported on their own if there are enough.

## Changes to this plan

Both were written down before any method ran on the exam.

- **One check needs the internet.** The rule says that the versions run without it. For
  Black 23.3.0 the change is in its GitHub action, which is not part of the installed
  package, so the check downloads Black's own source package from PyPI and runs the action
  from there with the installing step replaced.
- **The exam has only 17 statements that became wrong**, in 10 of its 24 releases. This is
  what the random choice gave, and no release was added or swapped because of it. The
  ranges will be wide, so a real advantage of Phantom may not be provable with this exam.
