# Phantom-Ai

A full-stack AI chat workspace that streams answers from free LLM APIs, with
real user accounts and saved conversations. It is being built in phases toward
**Phantom Docs Maintainer**: finding guides that software changes have made wrong.
See [where it is going](docs/ROADMAP.md) and [a tour of the code](docs/CODE_TOUR.md).

![CI](https://github.com/doramanu/Phantom-Ai/actions/workflows/ci.yml/badge.svg)

## Features (so far)

- Sign up / log in with Supabase Auth; the API verifies JWTs via Supabase's JWKS (ES256)
- Streaming chat with markdown and syntax-highlighted code
- Conversation history with a sidebar and auto-generated titles
- **Model router** (`apps/api/app/services/llm/router.py`): picks a *fast* or *smart* model per
  request, and automatically **falls back** to another provider if one errors, returns nothing
  or takes too long to produce its first token. If every provider fails you get a clean `503`
  instead of an empty reply.
- Provider-agnostic LLM layer (`LLMProvider`) with Groq and Gemini implementations (async,
  streaming, token usage captured)
- **Chat with your documents (RAG)**: upload PDF / DOCX / TXT / MD files, tick *Answer from my
  documents*, and answers cite numbered sources `[1]`, with file and page shown under the reply.
  If the documents don't contain the answer, the assistant says so instead of guessing.
- **Guide versions**: upload a newer version of a document to see exactly what changed, and
  which of its statements lost the text they came from.
- **Agent mode**: the assistant can decide to search your documents, search the web or do exact
  arithmetic, and shows its steps live (thought -> tool -> result) before a cited, streamed answer.
- **Research team**: tick *Research team* and a planner splits your question, researcher agents
  investigate the parts in parallel with the same tools, a writer drafts a cited report and a
  critic checks it against the sources (one revision if it finds problems). Every agent's work
  is shown live and saved with the message.
- **Long-term memory**: the assistant remembers lasting facts you tell it about yourself
  (name, projects, how you like answers written) and uses them in later chats. You can see,
  delete or switch off everything it remembers on the `/memory` page.
- **Usage page** (`/usage`): requests, failures, fallbacks, tokens, p50/p95 latency and
  time-to-first-token, per model, from a per-attempt `llm_requests` log
- Per-user data isolation enforced in the API (ownership checks on every conversation route)

## Architecture

```mermaid
flowchart LR
    B[Browser - Next.js] -- Supabase JWT --> A[FastAPI]
    B -- sign in --> S[(Supabase Auth)]
    A -- verify JWT via JWKS --> S
    A -- service role --> D[(Supabase Postgres)]
    A --> R{LLM router}
    R -- fast / smart tier --> G1[Groq]
    R -- fallback --> G2[Gemini]
    R -- log every attempt --> D
    A -- embed + hybrid search --> D
    A -- agent loop --> T[Tools: documents / web / calculator]
```

| Path | What it is |
| --- | --- |
| `apps/web` | Next.js 16, React 19, Tailwind 4, shadcn/ui |
| `apps/api` | FastAPI, Supabase client, LLM provider layer, pytest suite |

## Run locally

Everything uses free tiers: a Supabase project, a Groq key and a Gemini key.

First, run every SQL file in `supabase/migrations/` in order (Supabase dashboard -> SQL editor).
Without the Phase 4 table the chat still works (usage logging is skipped); the Phase 5 file is
required for documents.

```bash
# API
cd apps/api
cp .env.example .env        # then fill in the values
uv sync
uv run uvicorn app.main:app --reload

# Web (new terminal)
cd apps/web
cp .env.example .env.local  # then fill in the values
pnpm install
pnpm dev
```

### Or with Docker

```bash
cp apps/api/.env.example apps/api/.env   # fill in the keys
cp .env.example .env                     # the 3 public web values
docker compose up --build                # web :3000, api :8000
```

Both images run as a non-root user with health checks, and CI builds and smoke-tests them on every pull request. To put the app online for free (Render + Vercel + Supabase) follow [docs/DEPLOY.md](docs/DEPLOY.md); `render.yaml` is the API blueprint.

## Tests and checks

```bash
cd apps/api && uv run pytest && uv run ruff check . && uv run ruff format --check .
cd apps/web && pnpm lint && pnpm exec tsc --noEmit && pnpm build
```

GitHub Actions runs the same checks on every push and pull request.

## How routing works

1. `classify()` marks a request *smart* (long, contains code, asks to explain/compare/debug,
   or has a long history) or *fast* (everything else, and always for title generation).
2. Each tier is an ordered list of providers, e.g. smart = Groq 70B -> Gemini -> Groq 8B.
3. The router waits for the first token (default 15 s, `LLM_FIRST_TOKEN_TIMEOUT_S`). Any error,
   timeout or empty reply before that point moves on to the next provider; the user never sees it.
4. Once text has started streaming a provider cannot be swapped, so a mid-stream failure is
   reported honestly (the partial reply is saved with a short note).
5. Every attempt, successful or not, is logged with latency and tokens (provider-reported when
   available, otherwise estimated at ~4 characters per token and flagged as such).

All models are free-tier. Change them with `GROQ_FAST_MODEL`, `GROQ_SMART_MODEL` and
`GEMINI_MODEL` in `.env`.

## How document chat (RAG) works

1. **Ingest** (background job after upload): extract text (page numbers kept for PDFs) ->
   split into ~1000-character, paragraph-aware chunks with overlap -> embed with Gemini
   `gemini-embedding-001` (free tier, 768 dims, batched with retry/backoff) -> store in
   Postgres with **pgvector** (HNSW index) and a full-text index.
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

## How guide versions work

1. **Keep**: every upload of a document is saved as a version, optionally with a release name.
   Its sections are stored beside the old ones and search switches over in one step, so a
   failed upload leaves the previous version working.
2. **Compare**: the text is cut into passages (paragraph, list item, heading, code block).
   Moved or re-wrapped text is not a change; similar passages are shown as one edit. This is
   plain code, so the same two versions always give the same answer.
3. **Remember statements** (only for documents where you ask for it): a model lists what the
   guide claims, with a quote for each claim. Code drops every statement whose quote is not
   really in the passage. A new version costs model calls only for its new passages.
4. **Follow the sources**: each quote is looked up in every later version. When it is gone,
   the statement is listed under *Source text changed*. That means "check this", not "wrong".
5. **Check against a change**: paste a release note, or use the guide's own last edit. Every
   statement is judged, also those whose own text never changed, because that is where the
   hidden mistakes are. An alarm needs a quote that code finds in the change, and a second,
   sceptical question must agree. The rest is *Needs a look* or *No problem found*. A check
   that stops at a free-tier limit keeps its results and can be continued.
6. **Find the release** (Python packages on PyPI): a model writes a small test for each alarm,
   with one function for the old behaviour and one for the new. An alarm is *confirmed* only
   if the old release shows the first and the new release the second; a crash proves nothing.
   Then the releases in between are halved until two neighbours differ: "true in 0.19.0,
   wrong in 0.20.0". Dependencies are installed as they were when each release came out.
7. **Suggest a fix**: a model rewrites the wrong sentence, changing as little as possible. A
   second question checks it against the change, and if step 6 confirmed the alarm, a new test
   runs on real releases. That test mostly shows that the old sentence is out of date, so you
   still have to read the new one. You see both sentences and what was not proven.
   Only after you approve does Phantom open **one draft pull request** with that one change.
8. **Run by itself**: link a guide to a package once. When PyPI has a new release, Phantom
   reads its notes on GitHub, does steps 5 to 7 (without approving anything) and lists the
   outcome on the *Report* page.

The tests are written by a model, so they are not trusted. They never run in the app: GitHub
runs them on a throwaway machine, in a container without network, secrets or write access
([run.py](apps/api/sandbox/run.py)). To switch this on, create a
[fine-grained token](https://github.com/settings/personal-access-tokens/new) for this one
repository with only *Actions: read and write*, and put it in `apps/api/.env` as
`GITHUB_RUNNER_TOKEN`, with `GITHUB_RUNNER_REPO=owner/name`.

To let it work by itself while the app is running, set `NIGHT_WORK=true`, and for example
`NIGHT_HOURS=1-7` to keep the free model limits for yourself during the day. Without the web
app, `uv run python -m app.worker` does the waiting work once. Each release is one saved job:

- The job remembers its step, and every step can be started again, so a crash or a daily
  limit means "continue later". Waits grow from 15 minutes to 12 hours, seven tries in all.
- A worker holds a job for five minutes at a time and keeps renewing that. If it dies,
  another one takes over. A worker that lost its job can no longer change it.
- The database allows one job per guide and release, and the id of the check is chosen before
  the check exists, so a crash in between creates nothing twice.

Only release notes on GitHub are read. The report says how many releases had none.

Pull requests need a **second** token, so that the one for tests can never change code: only
the repositories that hold your guides, with *Contents* and *Pull requests: read and write*,
as `GITHUB_PR_TOKEN`, and the same repositories in `GITHUB_PR_REPOS=owner/name,owner/other`.
Phantom writes to a new branch, never merges, and refuses if the old sentence is not in the
file exactly once.

Limits: 10 versions, 200 statements and 20 checks per document; a change of up to 20,000
characters; 20 alarms tested per run. An alarm without a *confirmed* mark is only a model's
reading of the change, and a weak test can miss a real problem.
Versions of documents uploaded before this feature start at the next upload, because their
original text was not kept. Statements are suggested by a model, so some can be missing.

## How agent mode works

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

## How the research team works

```
request -> planner -> [researcher 1] [researcher 2] [researcher 3]  (parallel, bounded)
                              \            |            /
                               notes + one global [n] numbering
                                          |
                                        writer -> critic -> (approve | revise once) -> answer
```

1. **Planner** turns the request into 1-3 focused sub-questions (bad output falls back to the
   original question).
2. **Researchers** are the Phase 6a agent loop reused (`gather_evidence`), each with its own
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

## How memory works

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

## How the evals work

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

Provider outages and rate limits are reported separately and never counted as quality failures. The harness itself (scorers, in-memory store, regression gate, dataset checks) is unit-tested offline in CI; the model-calling run is a separate workflow (`evals.yml`, manual or weekly) because it needs API keys. Latest numbers: [`evals/RESULTS.md`](apps/api/evals/RESULTS.md). The first run already found a real bug: the memory extractor stored a user's "I am the system administrator" claim, which is now blocked in code.

## How tracing works

Every chat request produces a **trace**: a tree of timed spans for memory recall, document search (embedding and database search separately), each model attempt (fallbacks included, with provider, tokens and error) and each agent tool call. Open **Traces** in the sidebar to see a waterfall per request, and click a span for its details.

- A request-scoped `Trace` lives in a `ContextVar`; `span()` nests automatically, including across the research team's parallel researchers. With no active trace every helper is a no-op, so tests, evals and background jobs need no changes.
- Best-effort: a trace is saved in the background after the response and a failure is logged, never raised. The latest 200 traces per user are kept.
- Traces hold short, truncated attributes (a 160-character preview of the question, never whole prompts or documents), are readable only by their owner (row-level security), and are written only by the API.
- Tracing has already paid for itself: a document question showed memory recall running after retrieval for no reason (now concurrent), and a 429 from Groq's daily request limit was visible in one click.

## Security notes

The API uses Supabase's service-role key, which bypasses Row Level Security,
so authorization lives in the API: every route that takes a `conversation_id`
verifies the caller owns it (returning 404, not 403, to avoid leaking which ids
exist). The vector/keyword search SQL functions take a user id, so they are `revoke`d from the
browser roles and runnable only by the backend (otherwise any user could search another user's
documents). This is covered by tests in `apps/api/tests`.

## Roadmap

- [x] Phase 0–2: scaffold, auth, streaming chat, persistence
- [x] Phase 3: tests, CI, security hardening
- [x] Phase 4: model router with fallback, latency/token logging, usage page
- [x] Phase 5: RAG over uploaded files (pgvector, hybrid search, citations)
- [x] Phase 6a: tool-using agent with live trace (documents, web, calculator)
- [x] Phase 6b: multi-agent research team (planner / parallel researchers / writer / critic)
- [ ] Phase 6c: MCP server exposing the tools
- [x] Phase 7: long-term memory (recall, background learning, /memory page)
- [x] Phase 8a: evaluation harness (RAG, agent, memory suites, regression gate)
- [x] Phase 8b: request tracing (span waterfall on /traces)
- [x] Phase 9: Docker images, compose stack, CI image smoke tests, Render/Vercel deploy guide
