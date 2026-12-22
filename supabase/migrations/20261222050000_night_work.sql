-- Roadmap step 6: watch a package for new releases and check the guide by itself.
-- Run in the Supabase SQL editor (or `supabase db push`). Only adds two new tables.

-- One watched package per document.
create table if not exists public.guide_watches (
  document_id   uuid primary key references public.documents (id) on delete cascade,
  user_id       uuid not null references auth.users (id) on delete cascade,
  package       text not null check (char_length(package) between 1 and 62),
  last_release  text not null check (char_length(last_release) between 1 and 40),
  next_look_at  timestamptz not null default now(),
  looked_at     timestamptz,
  note          text,
  created_at    timestamptz not null default now()
);

-- The saved list of work: one row per document and new release.
create table if not exists public.night_jobs (
  id            uuid primary key default gen_random_uuid(),
  document_id   uuid not null references public.documents (id) on delete cascade,
  user_id       uuid not null references auth.users (id) on delete cascade,
  package       text not null,
  old_release   text not null,
  new_release   text not null,
  change_text   text not null check (char_length(change_text) <= 20000),
  releases      integer not null default 1,        -- how many this job covers
  without_note  integer not null default 0,        -- and how many had no note to read
  -- chosen before the check exists, so a crash in between cannot create two checks
  check_id      uuid not null default gen_random_uuid(),
  stage         text not null default 'check'
                check (stage in ('check', 'tests', 'fixes', 'done')),
  status        text not null default 'waiting'
                check (status in ('waiting', 'working', 'done', 'failed')),
  attempts      integer not null default 0,        -- failed tries of this stage
  run_after     timestamptz not null default now(),
  worker        uuid,                              -- who holds the job now
  lease_until   timestamptz,                       -- a dead worker loses it then
  note          text,
  summary       jsonb,
  finished_at   timestamptz,
  read_at       timestamptz,                       -- the user has seen the outcome
  created_at    timestamptz not null default now(),
  unique (document_id, new_release),               -- no release is checked twice
  check (status <> 'working' or (worker is not null and lease_until is not null)),
  check ((status = 'done') = (stage = 'done'))
);

create index if not exists night_jobs_open_idx
  on public.night_jobs (created_at) where status in ('waiting', 'working');

-- Users can read only their own rows; only the API (service role) writes.
alter table public.guide_watches enable row level security;
alter table public.night_jobs enable row level security;

drop policy if exists "users read own watches" on public.guide_watches;
create policy "users read own watches"
  on public.guide_watches for select using (auth.uid() = user_id);

drop policy if exists "users read own night jobs" on public.night_jobs;
create policy "users read own night jobs"
  on public.night_jobs for select using (auth.uid() = user_id);
