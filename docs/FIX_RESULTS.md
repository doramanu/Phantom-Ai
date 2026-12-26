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
