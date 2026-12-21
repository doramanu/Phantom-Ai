-- Phase 7: long-term memory. Short facts about a user ("prefers Python",
-- "is applying for internships in Germany"), extracted from their own chat
-- messages, embedded, and recalled by similarity in later conversations.
-- Run in the Supabase SQL editor (or `supabase db push`), after the earlier files.

create table if not exists public.user_memories (
  id                     uuid primary key default gen_random_uuid(),
  user_id                uuid not null references auth.users (id) on delete cascade,
  content                text not null check (char_length(content) between 3 and 300),
  embedding              vector(768) not null,
  source_conversation_id text,
  created_at             timestamptz not null default now(),
  last_used_at           timestamptz
);

create index if not exists user_memories_user_idx
  on public.user_memories (user_id, created_at desc);
create index if not exists user_memories_embedding_idx
  on public.user_memories using hnsw (embedding vector_cosine_ops);

-- One row per user who has changed the switch; no row means memory is ON.
create table if not exists public.memory_settings (
  user_id    uuid primary key references auth.users (id) on delete cascade,
  enabled    boolean not null default true,
  updated_at timestamptz not null default now()
);

-- Users may read only their own rows. The API writes with the service-role key
-- (bypasses RLS), so there are no insert/update/delete policies.
alter table public.user_memories enable row level security;
alter table public.memory_settings enable row level security;

drop policy if exists "users read own memories" on public.user_memories;
create policy "users read own memories"
  on public.user_memories for select using (auth.uid() = user_id);

drop policy if exists "users read own memory settings" on public.memory_settings;
create policy "users read own memory settings"
  on public.memory_settings for select using (auth.uid() = user_id);

-- Like the document search functions, this takes the user id as a parameter, so
-- it must NEVER be callable from the browser: only the backend's service role.
create or replace function public.match_memories(
  query_embedding vector(768),
  p_user_id uuid,
  match_count integer default 5
)
returns table (id uuid, content text, score double precision)
language sql stable
as $$
  select m.id, m.content, 1 - (m.embedding <=> query_embedding) as score
  from public.user_memories m
  where m.user_id = p_user_id
  order by m.embedding <=> query_embedding
  limit match_count;
$$;

revoke execute on function public.match_memories(vector, uuid, integer)
  from public, anon, authenticated;
grant execute on function public.match_memories(vector, uuid, integer)
  to service_role;
