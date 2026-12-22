-- Roadmap step 3: check every statement of a document against a change.
-- Run in the Supabase SQL editor (or `supabase db push`). Only adds two new tables.

create table if not exists public.guide_checks (
  id           uuid primary key default gen_random_uuid(),
  document_id  uuid not null references public.documents (id) on delete cascade,
  user_id      uuid not null references auth.users (id) on delete cascade,
  version      integer not null,          -- the document version that was checked
  title        text not null check (char_length(title) between 1 and 60),
  source       text not null check (source in ('text', 'version')),
  change_text  text not null check (char_length(change_text) <= 20000),
  status       text not null default 'working'
               check (status in ('working', 'ready', 'failed')),
  note         text,
  started_at   timestamptz not null default now(),   -- renewed while it works
  created_at   timestamptz not null default now()
);

create index if not exists guide_checks_document_idx
  on public.guide_checks (document_id, created_at desc);

-- One running check per document, even after two quick clicks.
create unique index if not exists guide_checks_one_working_idx
  on public.guide_checks (document_id) where status = 'working';

create table if not exists public.guide_check_results (
  id            uuid primary key default gen_random_uuid(),
  check_id      uuid not null references public.guide_checks (id) on delete cascade,
  statement_id  uuid not null references public.statements (id) on delete cascade,
  user_id       uuid not null references auth.users (id) on delete cascade,
  verdict       text not null check (verdict in ('wrong', 'unsure', 'true')),
  quote         text,                     -- the words in the change that prove it
  reason        text,
  created_at    timestamptz not null default now(),
  unique (check_id, statement_id),
  check (verdict <> 'wrong' or quote is not null)    -- no proof, no alarm
);

-- Users can read only their own rows; only the API (service role) writes.
alter table public.guide_checks enable row level security;
alter table public.guide_check_results enable row level security;

drop policy if exists "users read own guide checks" on public.guide_checks;
create policy "users read own guide checks"
  on public.guide_checks for select using (auth.uid() = user_id);

drop policy if exists "users read own guide check results"
  on public.guide_check_results;
create policy "users read own guide check results"
  on public.guide_check_results for select using (auth.uid() = user_id);
