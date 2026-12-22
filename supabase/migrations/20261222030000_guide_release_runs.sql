-- Roadmap step 4: confirm alarms by running code, and find the release that made a
-- statement wrong. Run in the Supabase SQL editor (or `supabase db push`). Only adds
-- two new tables.

-- One run per check: starting again replaces it.
create table if not exists public.guide_release_runs (
  id           uuid primary key default gen_random_uuid(),
  check_id     uuid not null unique references public.guide_checks (id) on delete cascade,
  user_id      uuid not null references auth.users (id) on delete cascade,
  package      text not null check (char_length(package) between 1 and 62),
  old_release  text not null check (char_length(old_release) between 1 and 40),
  new_release  text not null check (char_length(new_release) between 1 and 40),
  status       text not null default 'working'
               check (status in ('working', 'ready', 'failed')),
  note         text,
  started_at   timestamptz not null default now(),   -- renewed while it works
  created_at   timestamptz not null default now()
);

create table if not exists public.guide_release_tests (
  id            uuid primary key default gen_random_uuid(),
  run_id        uuid not null references public.guide_release_runs (id) on delete cascade,
  statement_id  uuid not null references public.statements (id) on delete cascade,
  user_id       uuid not null references auth.users (id) on delete cascade,
  code          text check (char_length(code) <= 4000),    -- the test, written by a model
  -- null: written, but not run yet
  outcome       text check (outcome in
                  ('changed', 'still_true', 'inconclusive', 'untestable')),
  last_true     text,
  first_wrong   text,
  unclear_between integer,
  why           text,
  created_at    timestamptz not null default now(),
  unique (run_id, statement_id),
  -- "changed" always names both releases
  check (outcome is distinct from 'changed'
         or (last_true is not null and first_wrong is not null))
);

-- Users can read only their own rows; only the API (service role) writes.
alter table public.guide_release_runs enable row level security;
alter table public.guide_release_tests enable row level security;

drop policy if exists "users read own release runs" on public.guide_release_runs;
create policy "users read own release runs"
  on public.guide_release_runs for select using (auth.uid() = user_id);

drop policy if exists "users read own release tests" on public.guide_release_tests;
create policy "users read own release tests"
  on public.guide_release_tests for select using (auth.uid() = user_id);
