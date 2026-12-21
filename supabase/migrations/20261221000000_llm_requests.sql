-- One row per provider attempt made by the LLM router (Phase 4).
-- Run in the Supabase SQL editor (or `supabase db push`).

create table if not exists public.llm_requests (
  id                uuid primary key default gen_random_uuid(),
  user_id           uuid not null references auth.users (id) on delete cascade,
  conversation_id   text,
  purpose           text not null default 'chat',   -- 'chat' | 'title'
  tier              text,                            -- 'fast' | 'smart'
  provider          text not null,
  model             text not null,
  status            text not null check (status in ('ok', 'error')),
  error             text,
  fell_back_from    text,                            -- 'provider/model' that failed first
  latency_ms        integer,
  first_token_ms    integer,
  prompt_tokens     integer,
  completion_tokens integer,
  tokens_estimated  boolean not null default false,
  created_at        timestamptz not null default now()
);

create index if not exists llm_requests_user_created_idx
  on public.llm_requests (user_id, created_at desc);

-- Users may read only their own rows. The API writes with the service-role key,
-- which bypasses RLS, so no insert/update/delete policies are needed.
alter table public.llm_requests enable row level security;

drop policy if exists "users read own llm requests" on public.llm_requests;
create policy "users read own llm requests"
  on public.llm_requests for select
  using (auth.uid() = user_id);
