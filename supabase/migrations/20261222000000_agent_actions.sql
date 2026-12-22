-- Approval-gated agent actions and the user's notes (Phase 6c).
-- Run in the Supabase SQL editor (or `supabase db push`).

create table if not exists public.agent_actions (
  id               uuid primary key default gen_random_uuid(),
  user_id          uuid not null references auth.users (id) on delete cascade,
  conversation_id  text,
  tool             text not null,
  args             jsonb not null,
  summary          text not null,
  status           text not null default 'pending'
                   check (status in ('pending', 'executing', 'executed',
                                     'rejected', 'failed')),
  result           jsonb,
  -- the agent had read web/document text before proposing this
  after_untrusted  boolean not null default false,
  created_at       timestamptz not null default now(),
  decided_at       timestamptz
);

create index if not exists agent_actions_user_created_idx
  on public.agent_actions (user_id, created_at desc);

create table if not exists public.notes (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references auth.users (id) on delete cascade,
  title       text not null check (char_length(title) between 1 and 120),
  content     text not null check (char_length(content) between 1 and 5000),
  created_at  timestamptz not null default now()
);

create index if not exists notes_user_created_idx
  on public.notes (user_id, created_at desc);

alter table public.agent_actions enable row level security;
alter table public.notes enable row level security;

drop policy if exists "users read own actions" on public.agent_actions;
create policy "users read own actions"
  on public.agent_actions for select using (auth.uid() = user_id);

drop policy if exists "users read own notes" on public.notes;
create policy "users read own notes"
  on public.notes for select using (auth.uid() = user_id);

-- Browsers may only read. Approving goes through the API, so nobody can forge,
-- edit or self-approve an action with the public key.
revoke insert, update, delete on public.agent_actions from anon, authenticated;
revoke insert, update, delete on public.notes from anon, authenticated;
