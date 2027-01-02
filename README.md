# Phantom-Ai

**Finds the sentences in your guides that a software update made wrong, shows since which
release, and prepares the fix for your approval.**

Phantom is for people who write guides about software: maintainers, teachers and teams with
their own handbooks. Give it a guide and the name of the Python or JavaScript package it is
about. Phantom reads every new release, compares it with each claim in the guide, and checks
its suspicions by running the old and the new version. You see the wrong sentence, the proof
and a suggested correction, and you decide what gets published.

**[See a real result, no account needed](https://doramanu.github.io/Phantom-Ai/)**

[![CI](https://github.com/doramanu/Phantom-Ai/actions/workflows/ci.yml/badge.svg)](https://github.com/doramanu/Phantom-Ai/actions/workflows/ci.yml)

[![Play the video: what Phantom does and how it works](docs/images/video.jpg)](https://doramanu.github.io/Phantom-Ai/phantom.mp4)

*Click the picture to watch the video (2 min 41 s, with sound and captions).*

## The problem

Software changes, but the guides about it often stay the same. The hardest case is a
sentence that becomes wrong **although nobody touched the text it came from**:

> **Guide:** "Failed requests are retried 3 times."<br>
> **New rule, on another page:** payment requests are never retried.

Watching the original text for edits misses this, because that text did not change. In a
small test on 12 real software changes, it missed 9 of 29 wrong statements.

Such mistakes stay for years. Of 140 guide sentences that a release had made wrong, 25 still
stand word for word in today's guides of 15 well-known projects, and are still wrong. The
middle one is 3 years old ([how this was counted](docs/STILL_WRONG_TODAY.md)).

## What Phantom does

```mermaid
flowchart LR
    A[New release<br>on PyPI or npm] --> B[Judge every<br>statement]
    B --> C[Test the alarms on<br>real old and new releases]
    C --> D[Suggest a<br>corrected sentence]
    D --> E{You<br>approve?}
    E -- yes --> F[One draft<br>pull request]
```

1. **Remembers** what a guide claims, with a quote from the guide for each claim.
2. **Watches** a Python or JavaScript package and reads the notes of each new release.
3. **Judges** every claim against the change. An alarm needs a quote that code can find in
   the release note, and a second, sceptical question must agree.
4. **Tests** each alarm: a model writes a small program, and it runs on real releases. The
   answer looks like "true in 0.19.0, wrong in 0.20.0".
5. **Suggests** a corrected sentence. After you approve, it opens one draft pull request.
6. **Checks itself**: it reads the pull request back from GitHub and warns you if anything
   other than the approved text changed.

It can do this by itself while the app is running, continues after a crash or a daily limit,
and lists the outcome on a report page. **It never publishes anything without your approval.**

## What it looks like

These are pictures of the running app, not drawings. The guide is a small one, written for this
test: ten statements about HTTPX 0.19.0, three of which became wrong in 0.20.0. Phantom found
these three and raised no false alarm. (On real guides it does miss some, see the results below.)
You can [try it with the same guide](examples/README.md).

![The home page: 3 sentences in your guides are wrong, with the first correction below](docs/images/home.jpg)

**A check.** The old words are crossed out and the suggested ones are blue. The line shows what a
test on real releases found: right in 0.19.0, wrong since 0.20.0. One of the three alarms got no
clear answer from its test, and the page says so.

![A check with three wrong statements, a correction and the release that made it wrong](docs/images/check.jpg)

**A code example.** Here one AI doubted a correction that was right. Phantom ran the new example
on the new release, got what the example shows, and kept it, with a note about the doubt.

![A corrected code example that was proven by running it](docs/images/example.jpg)

**Ask Phantom.** You ask by voice or by typing. The answers come from saved results, not from a
model, and the evidence is shown with them.

![Phantom reads out the first problem and shows the proof](docs/images/ask.jpg)

The page `/demo` shows one real, recorded result, without an account: the quickstart of HTTPX
0.19.0 against the release note of 0.20.0, with what Phantom got right, wrong and missed. It is
made by [`demo.py`](apps/api/evals/drift/demo.py) from saved answers.

## Results so far

Whether each statement is really wrong was settled by running the old and the new software,
not by asking a model. Of 81 settled statements, 29 became wrong.

| How to look for wrong statements | Found | Hidden ones found | Alarms that were right |
|---|---|---|---|
| Recheck everything | 26 of 29 | 6 of 9 | 26 of 46 |
| Watch the cited text | 20 of 29 | **0 of 9** | 20 of 36 |
| Search from the change | 22 of 29 | 2 of 9 | 22 of 39 |

*Hidden* means the cited text itself did not change.

- **Testing alarms on real releases helps.** 22 of 42 alarms were right before testing (52%).
  Of the 12 that a test confirmed, 10 were right (83%).
- **It finds the right release.** 10 of 11 searches named the correct one.
- **Fixing got better, and has limits.** The first version gave 8 of 24 wrong statements a good
  new sentence. Now Phantom corrects the whole paragraph: 25 of 36 got a good text, 2 a bad one,
  and 9 none ([how this was measured](docs/FIX_RESULTS.md), with two ideas that failed their
  test). For false alarms it sometimes writes a text too, so a person approves each one.

These numbers are from a pilot: 12 changes picked by hand, and the checker was improved on them.

**The exam.** The finished checker then ran once on 24 releases it had never seen, with
[rules fixed beforehand](docs/STUDY_PLAN.md). 17 of 173 statements had become wrong.

| On unseen releases | Found | Hidden ones found | Alarms that were right |
|---|---|---|---|
| **Phantom** | 14 of 17 | 6 of 8 | **14 of 15** |
| Recheck everything | 15 of 17 | 6 of 8 | 15 of 29 |
| Watch the cited text | 9 of 17 | **0 of 8** | 9 of 25 |

Two of the three goals set beforehand were met. The third was not: with only 17 wrong
statements, it was **not proven** that Phantom finds more than watching the cited text.

**The second study** asked only that, once, on 80 more releases. 71 statements had become wrong.

| On 80 more releases | Found | Hidden ones found | Alarms that were right |
|---|---|---|---|
| **Phantom** | 37 of 71 | 7 of 28 | **37 of 49** |
| Recheck everything | 55 of 71 | 13 of 28 | 55 of 107 |
| Watch the cited text | 43 of 71 | **0 of 28** | 43 of 97 |

**Phantom did not find more than watching the cited text.** The difference is within chance
(-21 to +3 points), but it points the wrong way. What held up is that its alarms are right far
more often (76% against 44%), and that it sees some hidden changes, which watching never can.

[Second study](docs/SECOND_STUDY_RESULTS.md) ·
[Exam results](docs/EXAM_RESULTS.md) ·
[Practice results](docs/PRACTICE_RESULTS.md) ·
[Pilot results](docs/PILOT_RESULTS.md) ·
[How the true answers were made](docs/DRIFT_ANSWERS.md) ·
[Wrong sentences that still stand today](docs/STILL_WRONG_TODAY.md) ·
[Closest related work](docs/ROADMAP.md#closest-work-to-read-before-claiming-anything-is-new)

## How it is built

```mermaid
flowchart LR
    B[Browser<br>Next.js] --> A[API<br>FastAPI]
    A --> D[(Supabase<br>Postgres + pgvector)]
    A --> R{Model router}
    R --> G1[Groq]
    R -- fallback --> G2[Gemini]
    A -- untrusted tests --> S[GitHub Actions<br>locked container]
    A -- approved fix --> P[Draft pull request]
```

- **Model output is checked by code.** Quotes must exist in the text, and a crashed test
  proves nothing.
- **Model-written code never runs in the app.** It runs on a throwaway GitHub machine, in a
  container without network, secrets or write access.
- **Long work survives crashes.** Each step is saved, and a worker holds a job only for a few
  minutes at a time. Real workers were killed in the middle of each step: only the
  interrupted part was repeated.
- **Failing models are replaced.** If one gives an error or no first word in time, the next
  one answers.
- **Every user sees only their own data.** The API checks ownership, and the database has
  row-level security as well.

[How each part works, in detail](docs/HOW_IT_WORKS.md) · [A tour of the code](docs/CODE_TOUR.md)

### Also in the app

Phantom began as an AI workspace, and the guide checker is built on it:

- streaming chat with saved conversations
- answers from your own documents, with numbered sources
- an agent that can search documents, search the web and calculate
- a research team: a planner, parallel researchers, a writer and a critic
- long-term memory that you can read, delete or switch off
- pages for usage and for a timeline of each request

## Try it with one command

This checks a guide in the terminal. It needs [uv](https://docs.astral.sh/uv/) and one free key
from [Groq](https://console.groq.com/keys), which it asks for. No database, no account for
Phantom.

```bash
cd apps/api
uv run python -m app.check_guide ../../examples/httpx-notes.rst --package httpx --since 0.19.0 --until 0.20.0
```

It reads the real release note and answers, among others:

```text
WRONG  httpx-notes.rst, line 20  (since httpx 0.20.0)
  Guide: HTTPX follows redirects automatically for every request.
  Note:  redirect responses are no longer automatically followed, unless specifically requested
```

Use your own guide and package the same way, `npm:name` for JavaScript.
[What it can and cannot do](docs/HOW_IT_WORKS.md#one-guide-in-the-terminal)

## Run it

The whole app keeps your guides, looks for new releases, tests alarms and suggests
corrections. You need Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 22 with
[pnpm](https://pnpm.io/), and free accounts at Supabase, Groq and Google AI Studio.

1. Create an empty project at [supabase.com](https://supabase.com/dashboard).
2. Let the setup ask for your keys. It says where to find each one, checks it and saves it on
   your computer:

   ```bash
   cd apps/api
   uv sync
   uv run python -m app.setup
   ```

   It also writes the script that makes the database tables, and says where to paste it. Run
   the setup again after that, until it says "Everything is ready".
3. Start the API:

   ```bash
   uv run uvicorn app.main:app --reload
   ```

4. Start the web app in a second terminal, then open <http://localhost:3000/register>:

   ```bash
   cd apps/web
   pnpm install
   pnpm dev
   ```

   For the links in Supabase's emails (new account, forgotten password), add
   `http://localhost:3000/**` in Supabase under Authentication > URL Configuration >
   *Redirect URLs*.

   Supabase sends an email with a link to confirm the new account. To skip that on your own
   computer, switch off *Confirm email* in Supabase under Authentication > Sign In / Providers.

**With Docker:** do steps 1 and 2, then run `docker compose up --build`. **Online for free:**
see [docs/DEPLOY.md](docs/DEPLOY.md).

Something does not work? Run the setup again: it checks every part.

Testing alarms, opening pull requests and working by itself are off at first.
[How to switch them on](docs/HOW_IT_WORKS.md#guides-from-a-new-release-to-a-fix)

## Ask Phantom from another AI tool

An AI assistant that reads an outdated guide gives an outdated answer. Phantom can warn it:
tools that support [MCP](https://modelcontextprotocol.io) can search your guides, and every
sentence that is known to be wrong comes with the proof and, if there is one, a correction.

```bash
cd apps/api
uv run python -m app.mcp_server --user you@example.com --config
```

This prints what to paste into the settings of the other tool, which then starts Phantom's
part by itself. It works on your own computer and **only reads**: the other tool cannot
approve, change or publish anything. What it reads goes to the AI model that the tool uses.

## Check it

```bash
cd apps/api && uv run pytest && uv run ruff check .     # about 1,000 tests, no keys needed
cd apps/web && pnpm lint && pnpm exec tsc --noEmit && pnpm build    # after the setup
cd apps/api && uv run python -m evals.drift.results exam    # the exam table, no keys needed
```

GitHub runs the first two on every pull request. The chat, agent and memory features have
their own [quality checks](apps/api/evals/RESULTS.md) with real models.

## Status

| Step | |
|---|---|
| Small test on 12 real changes | done |
| Remember versions and statements | done, by upload or from a GitHub project |
| Find statements a change made wrong | works, still misses some hidden ones |
| Name the release that did it | works for Python (PyPI) and JavaScript (npm) packages |
| Suggest a fix, open a draft pull request | works, sentences need a careful read |
| Run by itself | works while the app is running, or on GitHub's machines twice a day |
| Full study on 50 changes | done, two of three goals met |
| Second study on 80 releases | done, its one goal was not met |
| Ask by voice "What changed?" | built |
| Warn other AI tools about outdated guides | built, only reads |

The full plan is in the [roadmap](docs/ROADMAP.md).

## Licence

The code is under the [MIT licence](LICENSE). The study quotes short passages from the guides and
release notes of other open-source projects. These passages stay under the licences of their
projects, which are named with the source in every file of
[`evals/datasets/drift`](apps/api/evals/datasets/drift).
