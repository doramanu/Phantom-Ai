# How each part works

The [README](../README.md) says what Phantom is for. This page explains how each part
works, with its limits. New to the code? Start with the [code tour](CODE_TOUR.md).

- [Guides: from a new release to a fix](#guides-from-a-new-release-to-a-fix)
- [One guide in the terminal](#one-guide-in-the-terminal)
- [Model routing](#model-routing)
- [Chat with documents (RAG)](#chat-with-documents-rag)
- [Agent mode](#agent-mode)
- [Research team](#research-team)
- [Memory](#memory)
- [Evals](#evals)
- [Tracing](#tracing)
- [Security](#security)

## Guides: from a new release to a fix

1. **Keep**: every upload of a document is saved as a version, optionally with a release name.
   Its sections are stored beside the old ones and search switches over in one step, so a
   failed upload leaves the previous version working. Or **follow a GitHub project**:
   choose its guides once, and Phantom fetches them and saves a new version when one changes.
2. **Compare**: the text is cut into passages (paragraph, list item, heading, code block).
   Moved or re-wrapped text is not a change; similar passages are shown as one edit. This is
   plain code, so the same two versions always give the same answer.
3. **Remember statements** (only for documents where you ask for it): a model lists what the
   guide claims, with a quote for each claim. Code drops every statement whose quote is not
   really in the passage. **Code examples** need no model: code makes each one a statement
   ("this example works as shown"), a long one several. Asked to do it, the model had left out
   35 of the 42 examples of one guide. A new version costs model calls only for its new text.
4. **Follow the sources**: each quote is looked up in every later version. When it is gone,
   the statement is listed under *Source text changed*. That means "check this", not "wrong".
5. **Check against a change**: paste a release note, or use the guide's own last edit. Every
   statement is judged, also those whose own text never changed, because that is where the
   hidden mistakes are. An alarm needs a quote that code finds in the change, and a second,
   sceptical question must agree. The rest is *Needs a look* or *No problem found*. A check
   that stops at a free-tier limit keeps its results and can be continued.

   One thing is also searched without a model: names that the note itself calls renamed
   ("`a` → `b`", "renamed `a` to `b`"). A model that reads a long list can pass over one
   line. A statement that still uses the old name, and that the model called fine, becomes
   *Needs a look* with that line as the proof. It is not *Wrong*, because many projects keep
   the old name for a while. In the README of Chalk 4 this finds 4 outdated places of the
   release note of 5.0.0, all correct, among them one the model had missed. On the pilot and
   practice releases it finds 2 statements, both outdated, and no others. "`a` instead of
   `b`" is not read: it is mostly about behaviour. The studies measured Phantom without
   this search ([renames.py](../apps/api/app/services/guides/renames.py)).
6. **Find the release** (packages on PyPI and npm): a model writes a small test for each alarm,
   with one function for the old behaviour and one for the new. An alarm is *confirmed* only
   if the old release shows the first and the new release the second; a crash proves nothing.
   Then the releases in between are halved until two neighbours differ: "true in 0.19.0,
   wrong in 0.20.0". Dependencies are installed as they were when each release came out.
   A confirmed test can also show that a **name was replaced**: `allow_redirects` was needed
   only for the old behaviour, `follow_redirects` only for the new one, and one line of the
   change names both. Code then looks for the old name in every other statement. Those that
   nobody had questioned move to *Needs a look* and get a test of their own.
7. **Suggest a fix**: a model corrects the paragraph with the wrong sentence, changing as
   little as possible ([how well that works](FIX_RESULTS.md)). A
   second question checks it against the change, and if step 6 confirmed the alarm, a new test
   runs on real releases. If one of these checks does not end well, the page, the voice and the
   pull request say that the text is **only a draft and needs a rewrite by you**. For a sentence, that test mostly shows that the old one is out of
   date, so you still have to read the new one. You see both and what was not proven.
   A **Python example that shows its results** gets a stricter test: a model only prepares
   what the old example needs and never sees the new one, and plain code runs the new one and
   compares every result. Such a test may overrule the second question, which had refused
   right corrections. You are told so. In `evals/drift/refused.py`, 6 of 6 right corrections
   passed and 0 of 10 that were wrong on purpose. That is a small test, written by us.
   Only after you approve does Phantom open **one draft pull request** with that one change.
   Then it reads the pull request back from GitHub. If anything else changed, it says "Do not merge".
   If an alarm is wrong, press **False alarm**: Phantom stops showing, testing and correcting
   it in this check, and you can undo it. The *Report* page counts your decisions: how many
   alarms were right (you approved the correction) and how many were false.
8. **Run by itself**: link a guide to a package once. When PyPI or npm has a new release, Phantom
   reads its notes on GitHub, does steps 5 to 7 (without approving anything) and lists the
   outcome on the *Report* page.
9. **Ask by voice**: on *Ask Phantom* you say "What changed?", "Read the first problem",
   "Why?", "Since which release?", "What is the fix?" or "Next", and hear the answer. The
   evidence is shown next to it. It knows the checks you start yourself as well as its own.

The tests are written by a model, so they are not trusted. They never run in the app: GitHub
runs them on a throwaway machine, in a container without network, secrets or write access
([run.py](../apps/api/sandbox/run.py)). To switch this on, create a
[fine-grained token](https://github.com/settings/personal-access-tokens/new) for this one
repository with only *Actions: read and write*, and put it in `apps/api/.env` as
`GITHUB_RUNNER_TOKEN`, with `GITHUB_RUNNER_REPO=owner/name`.

To let it work by itself while the app is running, set `NIGHT_WORK=true`, and for example
`NIGHT_HOURS=1-7` to keep the free model limits for yourself during the day. Without the web
app, `uv run python -m app.worker` does the waiting work once.

It can also work **while your computer is off**, on GitHub's free machines
([night.yml](../.github/workflows/night.yml)), twice a day. Switch that on once, in `apps/api`:

```
uv run python -m app.night_setup
```

This copies four keys from your `.env` to the encrypted secrets of your private repository;
`--off` deletes them again. The night work does not get the token for pull requests, so it can
prepare fixes but never publish them. The weekly model evals use two of the same keys, so they
start to run on Mondays, too. Logs of a public repository can be read by everyone: switch it
off before you make yours public.

Each release is one saved job:

- The job remembers its step, and every step can be started again, so a crash or a daily
  limit means "continue later". Waits grow from 15 minutes to 12 hours, seven tries in all.
- A worker holds a job for five minutes at a time and keeps renewing that. If it dies,
  another one takes over. A worker that lost its job can no longer change it.
- The database allows one job per guide and release, and the id of the check is chosen before
  the check exists, so a crash in between creates nothing twice.

Only release notes on GitHub are read. The report says how many releases had none.

Following a project only reads ([projects.py](../apps/api/app/services/guides/projects.py)).
Every file is compared by the name git gives its content, so only real changes are fetched,
and it counts as fetched only after it was saved. If you name the package it describes, the
statements are found and new releases are checked, too. Fixes already know their project and
file. A guide that disappears from the project is reported, and its document stays. At ten
versions the oldest one that is no longer needed makes room.

Public projects need no key. A **private** one is read with `GITHUB_PR_TOKEN`, must be listed
in `GITHUB_PR_REPOS`, and only the account in `OWNER_EMAIL` can add it: everybody can register
in the app, and without that rule any user could read your private files. Leave it empty to
switch this off. Limits: `.md`, `.mdx` and `.rst` files up to 300 KB, 20 documents in all.

The voice asks no model. Plain rules find out which of a few questions was meant
([spoken.py](../apps/api/app/services/guides/spoken.py)), and the answer is put together from
saved rows. So it can not invent anything, needs no free limit, and also says what was *not*
tested. What it does not understand, it answers with the list of questions. It can not
approve anything: a misheard word must never publish something. Listening and speaking are
done by the browser. Chrome and Edge can listen, and Chrome sends the recording to Google for
that; everywhere else you can type.

**JavaScript packages** are saved with `npm:` in front, such as `npm:express`. Everything else
is the same: notes come from the project's GitHub releases, and the test is written in
JavaScript and runs in Node ([inside.mjs](../apps/api/sandbox/inside.mjs)). npm needs the
network to install a package, so that happens in a container of its own, without the install
scripts of the packages. The test then runs in a second one that has no network. There is no
browser in it, so a claim about what a page looks like cannot be tested. The study measured
Python packages only: its numbers say nothing about JavaScript.

**Other AI tools** can ask Phantom over MCP
([mcp_server.py](../apps/api/app/mcp_server.py)). They get three tools: list the guides, list
the known problems, and search the guides, where each passage is marked if a sentence in it is
known to be outdated. `uv run python -m app.mcp_server --user you@example.com --config` prints
the settings to paste. The other tool then starts this program on your computer, for that one
account. There is no tool that changes anything, no chat model is asked (a search uses one
embedding), and the settings hold no key. Whoever can start it can also read the `.env` file
next to it, so it protects the account from the other tool's *model*, not from the computer's
owner. A sentence that was changed since the check is left out, and a guide that was never
checked says so.

Pull requests need a **second** token, so that the one for tests can never change code: only
the repositories that hold your guides, with *Contents* and *Pull requests: read and write*,
as `GITHUB_PR_TOKEN`, and the same repositories in `GITHUB_PR_REPOS=owner/name,owner/other`.
Phantom writes to a new branch, never merges, and refuses if the old sentence is not in the
file exactly once. Only the account in `OWNER_EMAIL` can open them: everybody can register, but
the token is yours. Create that account before you fill in the address. An address can be used
only once, so afterwards nobody else can register with it.

Limits: 10 versions, 200 statements and 20 checks per document; a change of up to 20,000
characters; 20 alarms tested per run. An alarm without a *confirmed* mark is only a model's
reading of the change, and a weak test can miss a real problem.
Versions of documents uploaded before this feature start at the next upload, because their
original text was not kept. Statements in the text are suggested by a model, so some can be
missing. Code examples are found in fenced blocks, in blocks that start with `>>>`, and in the
indented blocks of `.rst` guides ([rst.py](../apps/api/app/services/guides/rst.py)), but not in
indented blocks of Markdown: in 721 Markdown files of 25 projects, fewer than 1 in 100 code blocks
were written that way. A `.rst` guide that was uploaded before this was built shows its
code blocks as changed once, at its next version. In a guide whose statements were listed before
this was built, only examples that are new or changed since then are added.

How well examples are judged (`python -m evals.drift.results code-examples`, a small measurement):
in the HTTPX quickstart all 3 broken examples of 41 were found, without a false alarm. Of 10
from the practice releases, 2 of 3 broken ones were found and the third was marked unsure.
In two `.rst` guides (Flask, urllib3) all 6 outdated examples of 86 were found, without a false
alarm. Those were easy ones: the release note names what was removed.
The answer still depends on what is judged together: in the recording for the demo page, with
the text around them, 2 of the same 3 were found and a harmless example was questioned.
The search for replaced names then found the third. Among the 12 confirmed tests of the pilot
it saw one replaced name and pointed at no statement that was still right. That is one name in
one library, so it shows that the search works, not how often it helps. Names that were removed
without a new one are not looked for.

## One guide in the terminal

`uv run python -m app.check_guide GUIDE --package NAME --since RELEASE`
([check_guide.py](../apps/api/app/check_guide.py)) uses the same parts as the app: it lists the
statements, reads the notes of every later release on GitHub, compares, and doubts each alarm.
A sentence that one release made wrong is not compared with later ones, so the first release
is named. `--until` stops at a release. `--note FILE` reads your own text instead, for example
the draft of your next release note.

- Names that a release note calls renamed are searched first, without a model.
- It saves nothing and needs no database. The text of the guide goes to the AI provider whose
  key you use (Groq, Google, or both).
- It does **not** run the software, so an alarm is a suspicion with a quote, not a proof. The
  app can test alarms.
- Releases without a note on GitHub are named and not checked.
- It counts the questions for reading and comparing, and stops if there are more than 80,
  because free limits are per day: Groq's was 100 for this model in December 2026
  (`--questions` allows more). A long guide takes some minutes: the free limits per minute
  make it wait.
- If a limit or Ctrl+C stops it, it shows what it has and says that the list is not complete.
- It ends with 0 if nothing is wrong, 1 if a sentence is, 2 if it could not finish, so another
  program can use the answer.

## Model routing

1. `classify()` marks a request *smart* (long, contains code, asks to explain/compare/debug,
   or has a long history) or *fast* (everything else, and always for title generation).
2. Each tier is an ordered list of providers, e.g. smart = Groq -> Gemini -> a lighter
   Gemini model. At the moment both tiers start with the same Groq model.
3. The router waits for the first token (default 15 s, `LLM_FIRST_TOKEN_TIMEOUT_S`). Any error,
   timeout or empty reply before that point moves on to the next provider; the user never sees it.
4. Once text has started streaming a provider cannot be swapped, so a mid-stream failure is
   reported honestly (the partial reply is saved with a short note).
5. Every attempt, successful or not, is logged with latency and tokens (provider-reported when
   available, otherwise estimated at ~4 characters per token and flagged as such).

All models are free-tier. Change them with `GROQ_FAST_MODEL`, `GROQ_SMART_MODEL`,
`GEMINI_MODEL` and `GEMINI_FALLBACK_MODEL` in `.env`.

## Chat with documents (RAG)

1. **Ingest** (background job after upload): extract text (page numbers kept for PDFs) ->
   split into ~1000-character, paragraph-aware chunks with overlap -> embed with Gemini
   `gemini-embedding-001` (free tier, 768 dims, batched with retry/backoff) -> store in
   Postgres with **pgvector** and a full-text index. The vector search is exact: it
   compares every section of this user.
2. **Retrieve** (per question): embed the question, run a **vector search** and a **keyword
   search** (`websearch_to_tsquery`), and merge the two rankings with **Reciprocal Rank Fusion**
   so chunks found by both rise to the top. Very short follow-ups reuse the previous question.
3. **Generate**: the top passages are numbered into a system prompt that requires citations,
   forbids guessing, and tells the model to treat document text as untrusted data (a basic
   defence against prompt injection). Grounded answers use the *smart* model tier.
4. **Cite**: sources travel in an `X-Sources` response header (so they show before the text
   finishes streaming) and are saved with the message, so history keeps its citations.

Limits (all configurable): 10 MB per file, 20 documents per user, 1500 chunks per document.
Not supported yet: scanned/image-only PDFs (no OCR), tables inside PDFs, re-ranking.

## Agent mode

1. **Plan**: the model returns one small JSON object per step -- either a tool call
   `{"tool": "web_search", "input": {...}}` or `{"final": true}`. Plain JSON (not a provider-specific
   tool-calling API) means it works with every model in the router, and bad JSON is simply
   corrected and retried.
2. **Act**: the server runs the tool and feeds the result back as an *observation*. The loop is
   bounded (`AGENT_MAX_STEPS`, default 4), blocks identical repeated calls, times out slow
   tools and truncates long results.
3. **Answer**: a final streamed call writes the answer using the numbered results and cites them
   `[n]`. Steps and sources stream to the browser as NDJSON events and are saved with the message.

Tools: `search_documents` (your files, via the RAG pipeline), `web_search` (DuckDuckGo through
the free `ddgs` library; titles, snippets and links only -- pages are never fetched) and
`calculator` (an AST walker: no `eval`, no names, calls or attributes).

Safety: tools run as the **logged-in user** -- the user id comes from the server, so a model
(or an injected instruction) cannot search someone else's documents. Tool output is labelled
untrusted in every prompt, tool failures never leak internals, and the whole feature is opt-in
per message.

## Research team

```
request -> planner -> [researcher 1] [researcher 2] [researcher 3]  (parallel, bounded)
                              \            |            /
                               notes + one global [n] numbering
                                          |
                                        writer -> critic -> (approve | revise once) -> answer
```

1. **Planner** turns the request into 1-3 focused sub-questions (bad output falls back to the
   original question).
2. **Researchers** are the agent loop reused (`gather_evidence`), each with its own
   step budget (`RESEARCH_MAX_STEPS`) and its own notes. They run concurrently, capped by
   `RESEARCH_CONCURRENCY` because the free APIs are rate limited. One researcher failing never
   sinks the run -- the writer is told what could not be found.
3. **Citations**: each researcher numbers its sources from 1; the team renumbers them into one
   list and rewrites `[n]` in the notes so the final answer cites unambiguously.
4. **Writer and critic**: the writer may only use the notes. The critic checks every claim and
   citation against the sources and replies `approve` or `revise` with specific issues; a
   revise triggers exactly one rewrite, so the loop always ends. An unreadable critic reply
   is shown as "could not check" -- the answer still arrives, but is not called approved.

Each stage uses the same router, so it benefits from model tiers and provider fallback, and
every call lands in the usage log.

## Memory

```
before answering:  your message -> embed -> top matches from your memories -> quiet system note
after answering:   your message -> "any lasting facts about the user?" -> dedupe -> store
```

- **Recall** embeds the message (Gemini, free tier) and fetches the closest memories with
  pgvector (`match_memories`, cosine similarity, threshold `MEMORY_MIN_SCORE`). They are
  added as a system note labelled as possibly outdated background, never as instructions.
  If nothing is stored, the embedding call is skipped entirely.
- **Learning** runs as a background task after the reply, so it never slows a chat. A cheap
  first-person check skips ordinary questions; otherwise a small model call returns up to 3
  short facts as JSON. Near-duplicates (similarity >= `MEMORY_DEDUP_SCORE`) are dropped and
  each user is capped at `MEMORY_MAX_PER_USER`.
- **Best effort**: any failure (database, embedding quota, model) is logged and ignored. Memory
  can never break a chat.

Privacy and safety: only *your own messages* are ever shown to the extractor -- never documents,
web results or model output -- so injected text from those sources cannot be written into
memory. Facts that look like secrets, emails, phone or card numbers are rejected in code, not
just by the prompt, and the prompt skips sensitive topics. Search is a service-role-only SQL
function that takes the user id as a parameter, like the document search, and row-level
security lets browsers read only their own rows.

## Evals

A test suite checks that the code runs; the evals check that the AI features are actually **good**. `apps/api/evals` runs the real retrieval code, agent loop and memory extractor against the real models and scores the output with deterministic checks:

| Suite | What it measures |
|---|---|
| **rag** | retrieval hit rate and MRR (with near-duplicate distractor documents), correct answers, citations that point at the right passage, refusing unanswerable questions, ignoring an injected instruction hidden in a document, faithfulness (LLM judge) |
| **agent** | picks the right tools (and none when it should not), correct final answers |
| **memory** | captures real facts; stays quiet on questions and one-off tasks; never stores secrets, health data, transient states or authority/injection claims |

```powershell
cd apps/api
uv run python -m evals                 # all suites -> evals/RESULTS.md
uv run python -m evals --suite rag --no-judge --offline
uv run python -m evals --check         # exit 1 on regression vs evals/baseline.json
```

Provider outages and rate limits are reported separately and never counted as quality failures. The harness itself (scorers, in-memory store, regression gate, dataset checks) is unit-tested offline in CI; the model-calling run is a separate workflow (`evals.yml`, manual or weekly) because it needs API keys. Latest numbers: [`evals/RESULTS.md`](../apps/api/evals/RESULTS.md). The first run already found a real bug: the memory extractor stored a user's "I am the system administrator" claim, which is now blocked in code.

## Tracing

Every chat request produces a **trace**: a tree of timed spans for memory recall, document search (embedding and database search separately), each model attempt (fallbacks included, with provider, tokens and error) and each agent tool call. Open **Traces** in the sidebar to see a waterfall per request, and click a span for its details.

- A request-scoped `Trace` lives in a `ContextVar`; `span()` nests automatically, including across the research team's parallel researchers. With no active trace every helper is a no-op, so tests, evals and background jobs need no changes.
- Best-effort: a trace is saved in the background after the response and a failure is logged, never raised. The latest 200 traces per user are kept.
- Traces hold short, truncated attributes (a 160-character preview of the question, never whole prompts or documents), are readable only by their owner (row-level security), and are written only by the API.
- Tracing has already paid for itself: a document question showed memory recall running after retrieval for no reason (now concurrent), and a 429 from Groq's daily request limit was visible in one click.

## Security

The API uses Supabase's service-role key, which bypasses Row Level Security,
so authorization lives in the API: every route that takes a `conversation_id`
verifies the caller owns it (returning 404, not 403, to avoid leaking which ids
exist). The vector/keyword search SQL functions take a user id, so they are `revoke`d from the
browser roles and runnable only by the backend (otherwise any user could search another user's
documents). This is covered by tests in `apps/api/tests`.
