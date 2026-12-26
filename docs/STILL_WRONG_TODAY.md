# Wrong sentences that still stand today

26 December 2026. Our two studies hold 140 sentences from the guides of 50 public projects that
a release made wrong. Running the old and the new version proved each one. How many of them
are still in the guides, years later?

| | Sentences a release made wrong | Still there word for word, and still wrong | Projects |
|---|---|---|---|
| First study | 69 | 4 (6%) | 2 |
| Second study | 71 | **21 (30%)** | 13 |
| Together | 140 | **25 (18%)** | 15 |

For 23 of the 25 the date of the release is on file. The middle one has been wrong for
**3.2 years**, the oldest for 5.6 years. These are well-kept projects that many people use.

## Three examples

| Guide | It says | What happens on the newest release |
|---|---|---|
| Hypercorn | It supports ASGI/2 | An ASGI/2 app gets an error 500, since 0.14.0 (2022) |
| httpcore | It has an async interface | After the install command of the guide, async code fails and asks for an extra package, since 1.0.0 (2023) |
| Uvicorn | It uses its `websockets` protocol by default | It uses `websockets-sansio`, since 0.50.0 (July 2026) |

Hypercorn's README was corrected on the day of the release. The same sentence in its docs was
forgotten. That is the kind of gap Phantom is built to find.

## How it was counted

1. Take every sentence that running the software had proven wrong. No checker takes part here,
   so this says nothing about how good Phantom is.
2. Look for it word for word in today's files of the project. Changelogs, pages about old
   releases and tests are not searched.
3. Run the same check again on the newest release. 3 sentences were true again and 1 had no
   clear answer.
4. Read the remaining 31 in their place. **6 were left out**, because they are right or do no
   harm where they stand today. For example, "Blinker provides support for signals" once
   stood under optional packages and now stands under the required ones.

## Limits

- The sentences were chosen because a release made them wrong. So 18% is a share of *those*, not
  of all sentences in guides.
- The two studies differ a lot, and we do not know why for sure. In the first one, some
  changes were found through their later correction, so those guides were already fixed.
- Reworded sentences that are still wrong are not counted. The true number may be higher.
- Some of the 25 are small. An incomplete list of allowed types confuses fewer readers than an
  example that fails.
- The step of reading them in their place is a judgement. All six reasons are in
  [`today.json`](../apps/api/evals/drift/today.json), under `left_out`.

## See it yourself

```bash
cd apps/api
uv run python -m evals.drift.results still-wrong-today   # the saved result, no keys needed
uv run python -m evals.drift.today --search FOLDER       # look again, downloads the 50 projects
```
