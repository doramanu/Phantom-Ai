-- One row per chat request (Phase 8b): a summary plus the span tree as JSON.
-- Run in the Supabase SQL editor (or `supabase db push`).

create table if not exists public.traces (
  id               uuid primary key,
  user_id          uuid not null references auth.users (id) on delete cascade,
  conversation_id  text,
  kind             text not null check (kind in ('chat', 'rag', 'agent', 'research')),
  status           text not null check (status in ('ok', 'error')),
  error            text,
  input_preview    text,
  duration_ms      integer not null,
  span_count       integer not null default 0,
  llm_calls        integer not null default 0,
  spans            jsonb not null default '[]'::jsonb,
  created_at       timestamptz not null default now()
);

create index if not exists traces_user_created_idx
  on public.traces (user_id, created_at desc);

-- Users may read only their own traces; the API writes with the service-role key
-- (bypasses RLS), so there are no insert/update/delete policies.
alter table public.traces enable row level security;

drop policy if exists "users read own traces" on public.traces;
create policy "users read own traces"
  on public.traces for select
  using (auth.uid() = user_id);

-- Defence in depth: browsers can read their own traces and nothing else.
revoke insert, update, delete on public.traces from anon, authenticated;
