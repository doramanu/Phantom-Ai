# Correcting the guide: the old way against the new one

Phantom's alarms are mostly right, but its corrections were the weakest part. This page has
the plan of a fair comparison and, below it, the result.

## The two ways

- **Paragraph** (until now): the model rewrites the whole paragraph with the wrong statement.
- **Section** (new): the model reads the whole section as numbered blocks and only says what to
  change: replace these words, or remove this block. Plain code puts that in. If this gives
  nothing, the paragraph way is the second try.

## Practice

The new way was built while looking at these 21 wrong statements, so this is no proof:

| 21 wrong statements | Text written | Good | Not good |
|---|---|---|---|
| Paragraph | 14 | 12 | 2 |
| Section | 17 | **14** | 3 (1 with a warning) |

What did not work at first: a second look at the whole section refused good corrections,
because *another* sentence there was also wrong. It now reads only what changed. And with
sections of 6,000 characters the model edited blocks that were not meant. It now gets 3,000.

## The plan for the exam releases, written before the run (26 December 2026)

The [exam](EXAM_RESULTS.md) ended with 15 alarms, 14 of them right. No correction was ever
written for them, and nobody had looked at them for this. So they are a fair test, once.

1. Both ways correct all 15 alarms once, with the same model (`gemini-flash-lite`), in the
   guide as it was in the old release. The same question gets the same answer in both ways.
2. The texts are mixed and read without the name of the way. **Good** means: right after the
   change, according to the release note, and it fits its place.
3. The new way stays in the app only if it gives **more good texts** and **not more bad texts
   without a warning**. If the number of good texts is the same, fewer bad ones decide. If
   that is the same too, the way that changes fewer words stays.
4. Nothing is changed after the run to make the result look better. 14 statements are few, so
   the result can say which way to use here, not how good either is in general.

## Result on the exam releases

| 14 wrong statements | Text written | Good | Bad without a warning |
|---|---|---|---|
| Paragraph | 11 | 11 | **0** |
| Section | 13 | **12** | 1 |

**By rule 3 the new way does not stay.** It has one more good text, but also a bad one where the
old way had none: true, but it says nearly the same sentence twice. For the one false alarm
neither way wrote a text.

The gain came from two statements where the old way gave nothing, because the text had to be
removed or replaced by a short note. That leads to another order: the paragraph way first, and
small edits **only where it gives nothing**. On the exam releases that would give 13 good texts
and no bad one. But the idea comes from these cases, so they cannot prove it.

## The plan for the second test, written before the run (26 December 2026)

1. The [pilot](PILOT_RESULTS.md) has 27 alarms (22 right, 5 false) for which neither way was ever
   tried in the whole guide. Same model, same reading as before.
2. The paragraph way runs first. Where it gives nothing, small edits get one try.
3. The second try stays in the app only if it adds **at least one good text** and **no bad text
   without a warning**. A text for a false alarm counts as bad. Otherwise it is taken out.
4. The first way is not judged here again: it is the same in both.

## Result of the second test

The second try wrote 3 texts. Two are good. The third is for a **false alarm**: it would have
removed a paragraph that was still right, without a warning. **By rule 3 it is taken out**, and
no third version is tried on the same cases. The code of both versions is in the commits
`1a44361` (section first) and `a096689` (section as the second try).

## What the app does, and how well

It keeps the paragraph way. The two tests are also the first measure of it on statements it was
not improved on:

| Really wrong statements | Text written | Good | Not good |
|---|---|---|---|
| Pilot, first version: quoted words only | 15 of 24 | 8 | 7 |
| Pilot, paragraph | 16 of 22 | **14** | 2 (1 with a warning) |
| Exam, paragraph | 11 of 14 | **11** | 0 |

- **25 of 36 right alarms get a good correction** (69%), and 25 of the 27 written texts are good.
- For 9 alarms nothing usable is written. The page then says that it needs a rewrite by a person
  and shows the proof.
- **False alarms are the weak spot:** for 3 of 6 a text was written, one of them with a warning.
  That is one more reason why a person approves each one.

## Limits

- One reader decided what is good: the author's tool, not an independent person. In the exam the
  texts were mixed and the way was hidden. In the second test they were read before it was shown.
- The pilot alarms come from the checker of the study, so they are 22 and not 24. The paragraph
  way was built because of the pilot's bad texts, so those cases are not fully new to it.
- "Good" does not say if a maintainer saves time. Only real maintainers can show that.

Count again without any keys: `cd apps/api && uv run python -m evals.drift.results corrections`
