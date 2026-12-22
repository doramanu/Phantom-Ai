-- Roadmap step 5: a corrected sentence for a wrong statement, approved by the user
-- before a draft pull request is opened. Only adds one new table.

create table if not exists public.guide_fixes (
  id            uuid primary key default gen_random_uuid(),
  check_id      uuid not null references public.guide_checks (id) on delete cascade,
  statement_id  uuid not null references public.statements (id) on delete cascade,
  user_id       uuid not null references auth.users (id) on delete cascade,
  old_text      text not null,
  new_text      text,
  -- writing -> ready -> opening -> opened, or rejected / failed
  status        text not null default 'writing'
                check (status in ('writing', 'ready', 'rejected', 'opening',
                                  'opened', 'failed')),
  note          text,
  -- what the release test said about the new sentence
  test_outcome  text check (test_outcome in ('passed', 'failed', 'none')),
  repo          text,
  path          text,
  pr_url        text,
  started_at    timestamptz not null default now(),
  created_at    timestamptz not null default now(),
  unique (check_id, statement_id),
  -- nothing can be approved or published without a new sentence
  check (status in ('writing', 'failed') or new_text is not null),
  check (status <> 'opened' or pr_url is not null)
);

alter table public.guide_fixes enable row level security;

drop policy if exists "users read own fixes" on public.guide_fixes;
create policy "users read own fixes"
  on public.guide_fixes for select using (auth.uid() = user_id);
