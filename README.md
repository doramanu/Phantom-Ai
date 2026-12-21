# Phantom-Ai

A full-stack AI chat workspace that streams answers from free LLM APIs, with
real user accounts and saved conversations. It is being built in phases toward
a multi-agent assistant (RAG, tool use, evaluation) — see the [roadmap](#roadmap).

![CI](https://github.com/doramanu/Phantom-Ai/actions/workflows/ci.yml/badge.svg)

## Features (so far)

- Sign up / log in with Supabase Auth; the API verifies JWTs via Supabase's JWKS (ES256)
- Streaming chat with markdown and syntax-highlighted code
- Conversation history with a sidebar and auto-generated titles
- Provider-agnostic LLM layer (`LLMProvider`) with Groq and Gemini implementations
- Per-user data isolation enforced in the API (ownership checks on every conversation route)

## Architecture

```mermaid
flowchart LR
    B[Browser - Next.js] -- Supabase JWT --> A[FastAPI]
    B -- sign in --> S[(Supabase Auth)]
    A -- verify JWT via JWKS --> S
    A -- service role --> D[(Supabase Postgres)]
    A --> L[LLM providers: Groq / Gemini]
```

| Path | What it is |
| --- | --- |
| `apps/web` | Next.js 16, React 19, Tailwind 4, shadcn/ui |
| `apps/api` | FastAPI, Supabase client, LLM provider layer, pytest suite |

## Run locally

Everything uses free tiers: a Supabase project, a Groq key and a Gemini key.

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

## Tests and checks

```bash
cd apps/api && uv run pytest && uv run ruff check . && uv run ruff format --check .
cd apps/web && pnpm lint && pnpm exec tsc --noEmit && pnpm build
```

GitHub Actions runs the same checks on every push and pull request.

## Security notes

The API uses Supabase's service-role key, which bypasses Row Level Security,
so authorization lives in the API: every route that takes a `conversation_id`
verifies the caller owns it (returning 404, not 403, to avoid leaking which ids
exist). This is covered by tests in `apps/api/tests`.

## Roadmap

- [x] Phase 0–2: scaffold, auth, streaming chat, persistence
- [x] Phase 3: tests, CI, security hardening
- [ ] Phase 4: model router with fallback, cost/latency logging
- [ ] Phase 5: RAG over uploaded files (pgvector, citations)
- [ ] Phase 6: agents and tools (planner / researcher / critic, MCP)
- [ ] Phase 7: memory
- [ ] Phase 8: evaluation harness and tracing
- [ ] Phase 9: Docker, background jobs, deployment
