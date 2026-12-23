-- Follow the guides of a GitHub project: Phantom fetches them, and notices changes.
-- Run in the Supabase SQL editor (or `supabase db push`). Only adds two new tables.

create table if not exists public.guide_projects (
  id            uuid primary key default gen_random_uuid(),
  user_id       uuid not null references auth.users (id) on delete cascade,
  repo          text not null check (repo ~ '^[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}$'),
  private       boolean not null default false,
  -- optional: the package its guides describe, and the release they are right for
  package       text check (char_length(package) between 1 and 62),
  release       text check (char_length(release) between 1 and 40),
  not_followed  integer not null default 0,       -- guides there that were not chosen
  next_look_at  timestamptz not null default now(),
  looked_at     timestamptz,
  busy_until    timestamptz,                      -- one worker at a time
  note          text,
  created_at    timestamptz not null default now(),
  unique (user_id, repo),
  check ((package is null) = (release is null))
);

-- Which file a document comes from. Deleting a project keeps its documents.
create table if not exists public.project_guides (
  document_id   uuid primary key references public.documents (id) on delete cascade,
  project_id    uuid not null references public.guide_projects (id) on delete cascade,
  user_id       uuid not null references auth.users (id) on delete cascade,
  path          text not null check (char_length(path) between 1 and 200),
  sha           text,                             -- the saved file; null: not fetched yet
  note          text,
  created_at    timestamptz not null default now(),
  unique (project_id, path)
);

-- Users can read only their own rows; only the API (service role) writes.
alter table public.guide_projects enable row level security;
alter table public.project_guides enable row level security;

drop policy if exists "users read own projects" on public.guide_projects;
create policy "users read own projects"
  on public.guide_projects for select using (auth.uid() = user_id);

drop policy if exists "users read own project guides" on public.project_guides;
create policy "users read own project guides"
  on public.project_guides for select using (auth.uid() = user_id);
