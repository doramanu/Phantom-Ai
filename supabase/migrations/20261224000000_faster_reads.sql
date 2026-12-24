-- Indexes for reads that got slower with every new row, and an exact vector search.
-- Run in the Supabase SQL editor (or `supabase db push`). Changes no data.

create index if not exists messages_conversation_idx
  on public.messages (conversation_id, created_at);
create index if not exists conversations_user_idx
  on public.conversations (user_id, updated_at desc);
create index if not exists document_chunks_user_idx
  on public.document_chunks (user_id);

-- The approximate (HNSW) indexes looked for the nearest rows of ALL users first and kept
-- those of one user after that, so a user with few rows could get none. One user has at
-- most a few thousand rows: comparing all of them is exact, and quick with the indexes
-- on user_id.
drop index if exists public.document_chunks_embedding_idx;
drop index if exists public.user_memories_embedding_idx;
