# Code tour: what is inside Phantom

Read this before changing code, and be able to explain each part in your own words.
The details of each part are in [How each part works](HOW_IT_WORKS.md).

## The big picture

```
Browser (apps/web)  -->  API (apps/api)  -->  Database (Supabase)
                              |
                              +--> AI models (Groq, Gemini)
```

- **apps/web** is what you see. It is built with Next.js.
- **apps/api** does the thinking. It is built with FastAPI (Python).
- **supabase/migrations** holds the SQL that creates the database tables.

## What happens when you send a message

1. The browser sends your message with a login token.
2. `app/core/security.py` checks the token is real and finds your user id.
3. `app/main.py` checks the conversation belongs to you.
4. Depending on your choice it answers directly, searches your documents, runs one
   agent, or runs a research team.
5. `app/services/llm/router.py` picks a model. If it fails before the first word, the
   next one is tried.
6. The answer streams back and is saved.

## The parts

| Folder under `apps/api/app/services` | Job | Start reading at |
|---|---|---|
| `llm/` | Talk to AI models, switch when one fails | `router.py` |
| `rag/` | Answer from your documents | `retrieval.py` |
| `guides/` | Keep versions of a document, remember its statements, find those a change made wrong and since which release, suggest a fix, do all that by itself for new releases, and answer spoken questions about it | `compare.py`, `judge.py`, `releases.py`, `fix.py`, then `night.py` |
| `agent/` | Use tools step by step; the research team | `loop.py`, then `team.py` |
| `memory/` | Remember facts about you | `service.py` |
| `chat/` | Save conversations and titles | `conversations.py` |
| `tracing.py` | Record how long each step took | top of the file |

Elsewhere: `sandbox/` runs untrusted tests on GitHub's computers, `app/routes/` are the web
addresses, `app/mcp_server.py` answers other AI tools, `evals/` measures quality, `tests/` checks that nothing broke.

## Five ideas worth understanding

**1. The API checks ownership itself.** It uses a database key that can read everything,
so every query must filter by your user id. Forgetting that once would leak data.

**2. Fallback only works before the first word.** After text has reached you, another
model cannot take over cleanly, so the error is shown instead.

**3. Hybrid search.** Documents are searched by meaning and by exact words. The two
ranked lists are combined, so passages found by both come first.

**4. The agent is bounded.** It gets a few steps, cannot repeat the same call, and each
tool has a time limit. Without limits it could loop forever.

**5. Models only propose changes.** A corrected sentence is saved, not published. The pull
request is opened only when you press Approve, and only once. This matters because the
model can be wrong, and a document could try to trick it.

## Words you will meet

| Word | Meaning |
|---|---|
| LLM | The AI model that writes text |
| Embedding | A list of numbers that captures what a text means |
| RAG | Search documents first, then answer using what was found |
| Agent | A model that chooses tools and uses the results |
| Token | A small piece of text; free limits are counted in tokens |
| Eval | A test that measures how good the answers are |
| Migration | SQL that changes the database structure |

## Check yourself

Answer these without looking:

1. Why does the API check who owns a conversation?
2. When can the router switch to another model, and when not?
3. Why search documents in two ways?
4. What stops the agent running forever?
5. Why does a fix wait for approval?

## How to run the checks

```bash
cd apps/api && uv run pytest && uv run ruff check .
cd apps/web && pnpm lint && pnpm exec tsc --noEmit
```

## How we name things

- **Branches:** `feat/...`, `fix/...`, `docs/...`, `research/...`
- **Commits:** `type(area): what changed`, for example
  `fix(agent): report an unreadable critic reply as unverified`
- **One pull request does one job.** It is merged only when all checks pass.
