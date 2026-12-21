-- Phase 5: documents + embedded chunks for retrieval-augmented chat.
-- Run in the Supabase SQL editor (or `supabase db push`).

create extension if not exists vector with schema extensions;

create table if not exists public.documents (
  id            uuid primary key default gen_random_uuid(),
  user_id       uuid not null references auth.users (id) on delete cascade,
  filename      text not null,
  content_type  text,
  size_bytes    integer,
  status        text not null default 'processing'
                check (status in ('processing', 'ready', 'failed')),
  error         text,
  chunk_count   integer not null default 0,
  created_at    timestamptz not null default now()
);

create index if not exists documents_user_created_idx
  on public.documents (user_id, created_at desc);

-- 768 dimensions = Gemini embeddings (gemini-embedding-001, free tier).
create table if not exists public.document_chunks (
  id           uuid primary key default gen_random_uuid(),
  document_id  uuid not null references public.documents (id) on delete cascade,
  user_id      uuid not null references auth.users (id) on delete cascade,
  chunk_index  integer not null,
  page         integer,
  content      text not null,
  embedding    vector(768) not null,
  fts          tsvector generated always as (to_tsvector('english', content)) stored
);

create index if not exists document_chunks_document_idx
  on public.document_chunks (document_id);
create index if not exists document_chunks_embedding_idx
  on public.document_chunks using hnsw (embedding vector_cosine_ops);
create index if not exists document_chunks_fts_idx
  on public.document_chunks using gin (fts);

-- Row Level Security: users can read only their own rows. The API writes with
-- the service-role key (bypasses RLS), so no write policies are needed.
alter table public.documents enable row level security;
alter table public.document_chunks enable row level security;

drop policy if exists "users read own documents" on public.documents;
create policy "users read own documents"
  on public.documents for select using (auth.uid() = user_id);

drop policy if exists "users read own chunks" on public.document_chunks;
create policy "users read own chunks"
  on public.document_chunks for select using (auth.uid() = user_id);

-- Citations are stored with the assistant message that used them.
alter table public.messages add column if not exists sources jsonb;

-- Search functions. They take the user id as a parameter, so they must NEVER be
-- callable from the browser (otherwise any user could search another user's
-- documents by passing a different id). Only the backend's service role may run them.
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
