-- Roadmap step 2: remember every version of a document, and the statements in it.
-- Run in the Supabase SQL editor (or `supabase db push`). Existing documents keep
-- working: they are version 1, but their old text was never saved.

create table if not exists public.document_versions (
  id           uuid primary key default gen_random_uuid(),
  document_id  uuid not null references public.documents (id) on delete cascade,
  user_id      uuid not null references auth.users (id) on delete cascade,
  version      integer not null check (version >= 1),
  label        text check (char_length(label) <= 60),   -- e.g. a release: 'v1.5'
  filename     text not null,
  size_bytes   integer,
  sha256       text not null,
  status       text not null default 'processing'
               check (status in ('processing', 'ready', 'failed')),
  error        text,
  passages     jsonb not null default '[]'::jsonb,      -- [{"page": 1, "text": ".."}]
  created_at   timestamptz not null default now(),
  unique (document_id, version)
);

-- A statement was seen in first_version. last_version is the newest version that
-- still contains the passage it cites: lower than the current version means its
-- source text was edited or removed.
create table if not exists public.statements (
  id             uuid primary key default gen_random_uuid(),
  document_id    uuid not null references public.documents (id) on delete cascade,
  user_id        uuid not null references auth.users (id) on delete cascade,
  content        text not null check (char_length(content) between 10 and 300),
  cited          text not null,
  page           integer,
  first_version  integer not null check (first_version >= 1),
  last_version   integer not null,
  created_at     timestamptz not null default now(),
  check (last_version >= first_version)
);

create index if not exists statements_document_idx
  on public.statements (document_id, last_version);

alter table public.documents
  add column if not exists current_version integer not null default 1,
  -- null: this document's statements were never asked for
  add column if not exists statements_status text
    check (statements_status in ('working', 'ready', 'failed')),
  add column if not exists statements_note text,
  -- how far the statements have been read: this version, up to this many passages
  -- (null: all of them)
  add column if not exists statements_version integer,
  add column if not exists statements_read integer,
  -- the version up to which every cited passage was looked for
  add column if not exists statements_followed integer,
  add column if not exists statements_started_at timestamptz;

-- New sections are stored beside the old ones; changing documents.current_version
-- switches search from old to new in one step.
alter table public.document_chunks
  add column if not exists version integer not null default 1;

-- Users can read only their own rows; only the API (service role) writes.
alter table public.document_versions enable row level security;
alter table public.statements enable row level security;

drop policy if exists "users read own document versions" on public.document_versions;
create policy "users read own document versions"
  on public.document_versions for select using (auth.uid() = user_id);

drop policy if exists "users read own statements" on public.statements;
create policy "users read own statements"
  on public.statements for select using (auth.uid() = user_id);

-- Same functions as before, now limited to the current version.
create or replace function public.match_chunks_vector(
  query_embedding vector(768),
  p_user_id uuid,
  match_count integer default 20,
  p_document_ids uuid[] default null
)
returns table (
  id uuid, document_id uuid, filename text,
  chunk_index integer, page integer, content text, score double precision
)
language sql stable
as $$
  select c.id, c.document_id, d.filename, c.chunk_index, c.page, c.content,
         1 - (c.embedding <=> query_embedding) as score
  from public.document_chunks c
  join public.documents d on d.id = c.document_id
  where c.user_id = p_user_id
    and d.status = 'ready'
    and c.version = d.current_version
    and (p_document_ids is null or c.document_id = any (p_document_ids))
  order by c.embedding <=> query_embedding
  limit match_count;
$$;

create or replace function public.match_chunks_keyword(
  query_text text,
  p_user_id uuid,
  match_count integer default 20,
  p_document_ids uuid[] default null
)
returns table (
  id uuid, document_id uuid, filename text,
  chunk_index integer, page integer, content text, score double precision
)
language sql stable
as $$
  select c.id, c.document_id, d.filename, c.chunk_index, c.page, c.content,
         ts_rank_cd(c.fts, q)::double precision as score
  from public.document_chunks c
  join public.documents d on d.id = c.document_id,
       websearch_to_tsquery('english', query_text) q
  where c.user_id = p_user_id
    and d.status = 'ready'
    and c.version = d.current_version
    and c.fts @@ q
    and (p_document_ids is null or c.document_id = any (p_document_ids))
  order by score desc
  limit match_count;
$$;

revoke execute on function public.match_chunks_vector(vector, uuid, integer, uuid[])
  from public, anon, authenticated;
revoke execute on function public.match_chunks_keyword(text, uuid, integer, uuid[])
  from public, anon, authenticated;
grant execute on function public.match_chunks_vector(vector, uuid, integer, uuid[])
  to service_role;
grant execute on function public.match_chunks_keyword(text, uuid, integer, uuid[])
  to service_role;
